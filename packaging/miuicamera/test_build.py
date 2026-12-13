import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import build


class CameraModuleTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / 'module.zip'
        self.apk = 'surya-main/product/priv-app/MiuiCamera/MiuiCamera.apk'
        self.blobs = {'surya-main/vendor/build.prop': b'ro.product.vendor.device=surya\n',
                      'surya-main/vendor/lib64/hw/camera.qcom.so': b'not an app library',
                      'surya-main/system/etc/device_features/surya.xml': b'<features/>',
                      'surya-main/system/bin/other': b'not included'}
        buf = io.BytesIO()
        with ZipFile(buf, 'w') as apk:
            apk.writestr('AndroidManifest.xml', 'com.android.camera'.encode('utf-16le'))
            apk.writestr('lib/arm64-v8a/libtest.so', b'\x7fELF\x02\x01' + bytes(12) + b'\xb7\0')
        self.blobs[self.apk] = buf.getvalue()

    def pack(self):
        build.build(self.blobs, self.blobs.__getitem__, self.output)

    def test_module(self):
        self.pack()
        with ZipFile(self.output) as module:
            self.assertIsNone(module.testzip())
            self.assertEqual(module.read(build.APP + '/SuryaMiuiCamera.apk'), self.blobs[self.apk])
            self.assertIn(build.APP + '/lib/arm64/libtest.so', module.namelist())
            self.assertIn('system/etc/device_features/surya.xml', module.namelist())
            self.assertFalse(any('/vendor/' in n or '/bin/' in n for n in module.namelist()))
            subprocess.run(['sh', '-n'], input=module.read('customize.sh'), check=True)
        with self.assertRaises(FileExistsError):
            self.pack()

    def test_module_files(self):
        self.pack()
        with ZipFile(self.output) as module:
            names = module.namelist()
            for name in ('module.prop', 'customize.sh', 'system.prop', 'sepolicy.rule',
                         'post-fs-data.sh', 'service.sh', 'uninstall.sh',
                         build.APP + '/SuryaMiuiCamera.apk',
                         'system/etc/device_features/surya.xml'):
                self.assertIn(name, names)
            for name in ('customize.sh', 'post-fs-data.sh', 'service.sh', 'uninstall.sh'):
                subprocess.run(['sh', '-n'], input=module.read(name), check=True)
            module_prop = module.read('module.prop')
            self.assertIn(b'id=surya_miuicamera', module_prop)
            self.assertIn(b'needRamdisk=false', module_prop)
            self.assertIn(b'ro.product.device=surya', module.read('system.prop'))
            self.assertIn(b'platform_app camera_device', module.read('sepolicy.rule'))
            self.assertIn(b'persist.surya.miuicamera.restart_hal', module.read('service.sh'))

    def test_zip_and_directory(self):
        source = self.root / 'dump'
        archive = self.root / 'dump.zip'
        with ZipFile(archive, 'w') as z:
            for path, data in self.blobs.items():
                z.writestr(path, data)
                dest = source / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
        for dump in (archive, source):
            subprocess.run([sys.executable, build.__file__, dump, '-o', self.output],
                           stdout=subprocess.PIPE, check=True)
            with ZipFile(self.output) as z:
                self.assertEqual(z.read(build.APP + '/SuryaMiuiCamera.apk'), self.blobs[self.apk])
            self.output.unlink()

    def test_installer_guards(self):
        setup = r'''
abort() { exit 1; }
set_perm_recursive() { :; }
ui_print() { :; }
getprop() { case "$1" in *.sdk) echo "$sdk";; *) echo "$device";; esac; }
pm() { case "$1" in list) echo package:android;; path) echo "$existing";; esac; }
'''
        for ksu, sdk, device, existing, ok in [
            ('true', '35', 'surya', '', True), ('false', '35', 'surya', '', False),
            ('true', '36', 'surya', '', False), ('true', '35', 'karna', '', False),
            ('true', '35', 'surya', 'package:/data/app/other.apk', False)]:
            result = subprocess.run(['sh'], input=setup + build.CUSTOMIZE, text=True,
                                    env=dict(KSU=ksu, sdk=sdk, device=device, existing=existing))
            self.assertEqual(result.returncode == 0, ok)

    def test_reject_wrong_device(self):
        self.blobs['surya-main/vendor/build.prop'] = b'ro.product.vendor.device=karna\n'
        with self.assertRaises(ValueError):
            self.pack()

    def test_reject_pointer(self):
        self.blobs[self.apk] = b'version https://git-lfs.github.com/spec/v1'
        with self.assertRaisesRegex(ValueError, 'LFS'):
            self.pack()

    def test_reject_conflict(self):
        self.blobs[self.apk.replace('product/', 'system/')] = self.blobs[self.apk]
        with self.assertRaises(ValueError):
            self.pack()


if __name__ == '__main__':
    unittest.main()

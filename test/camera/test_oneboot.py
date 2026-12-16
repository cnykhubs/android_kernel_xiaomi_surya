# SPDX-License-Identifier: Apache-2.0
"""Simulate the early KernelSU hook without root, mounts or device binaries."""
import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path

import complete_inputs
import elf_check
import minimal
import package
import prepare

SCRIPTS = prepare.HERE / 'oneboot'
MOCK = '''
KSU=true
getprop() {
    case "$1" in
        ro.product.device) echo surya;;
        ro.lineage.version) echo 22.2-20261207-NIGHTLY-surya;;
        ro.vendor.build.version.incremental) echo df90a68016;;
        ro.build.version.sdk) echo 35;;
        init.svc.cameraserver) echo stopped;;
    esac
}
getenforce() { echo Enforcing; }
fake_ls() { echo u:object_r:cameraserver_exec:s0; }
fake_chcon() { return 0; }
fake_mount() {
    [ -e disable ] && [ ! -e armed ] && cp "$3" "$4"
}
fake_umount() { echo stock > "$1"; }
'''


def sha(name):
    return hashlib.sha256((name + '\n').encode()).hexdigest()


class Trial(unittest.TestCase):
    def test_inputs(self):
        paths = {p.get('path', p.get('name')) for p in prepare.manifest().findall('project')}
        selected = minimal.selected(paths)
        for required in ['toolchain/pgo-profiles', 'frameworks/av', 'build/soong', 'vendor/xiaomi/surya']:
            self.assertIn(required, selected)
        msg = 'error: missing fake/a.mk or ../other/file.mk or example/src/file.mk'
        self.assertEqual(complete_inputs.missing(msg, {'example', 'other'}), ['example'])
        msg = 'error: depends on undefined module "external_wpa_supplicant_8_license".'
        self.assertEqual(complete_inputs.missing(msg, {'external/wpa_supplicant_8', 'external/other'}),
                         ['external/wpa_supplicant_8'])

    def test_reject_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'baseline').write_bytes(b'invalid')
            (root / 'patched').write_bytes(b'invalid')
            with self.assertRaises(subprocess.CalledProcessError):
                package.package(root)
            self.assertFalse(list(root.glob('*.zip')))

    def test_package_uses_audited_tmpfs_module(self):
        scripts = package.module_scripts('a' * 64)
        self.assertIn('id=surya_camera_service_trial_v2', scripts['module.prop'])
        self.assertIn('/system/bin/mount -t tmpfs', scripts['post-mount.sh'])
        self.assertIn('safe_mount_flags /proc/1/mountinfo "$server"', scripts['post-mount.sh'])
        self.assertIn('same_tmpfs_mount /proc/1/mountinfo "$scratch" "$server"', scripts['post-mount.sh'])
        self.assertNotIn('mount -o bind "$PWD/candidate"', scripts['post-mount.sh'])
        self.assertIn('mount-safety.sh', scripts)

    def test_boot(self):
        for case in ('ok', 'disabled', 'unarmed', 'qcfa', 'pending', 'config', 'candidate',
                     'stock', 'symlink', 'late', 'rom', 'running', 'context', 'chcon', 'mount',
                     'corrupt', 'permissive'):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                self.run_case(Path(tmp), case)

    def run_case(self, root, case):
        for name in ('config', 'candidate', 'stock'):
            (root / name).write_text(('changed' if case == name else name) + '\n')
        if case == 'symlink':
            (root / 'candidate').rename(root / 'file')
            (root / 'candidate').symlink_to(root / 'file')
        if case != 'unarmed':
            (root / 'armed').touch()
        if case == 'disabled':
            (root / 'disable').touch()
        if case in ('qcfa', 'pending'):
            directory = 'modules' if case == 'qcfa' else 'modules_update'
            marker = root / directory / 'surya_qcfa_probe/armed'
            marker.parent.mkdir(parents=True)
            marker.touch()
        guard = (SCRIPTS / 'guard.sh').read_text()
        for key, value in [('/system/bin/cameraserver', './stock'), ('/data/adb/', './'),
                           ('/vendor/etc/camera/camxoverridesettings.txt', './config'),
                           (elf_check.STOCK_SHA, sha('stock')), ('@PAYLOAD_SHA256@', sha('candidate')),
                           ('f5a6dcb29b8a27e011cac3acae6eda0ab2399202c5e74408a766e934f13ac27b', sha('config'))]:
            guard = guard.replace(key, value)
        (root / 'guard.sh').write_text(guard)
        mock = MOCK
        for key, old, new in [('late', 'KSU=true', 'KSU=true; KSU_LATE_LOAD=1'),
                              ('rom', '20261207', '20261208'), ('running', 'stopped', 'running'),
                              ('context', 'cameraserver_exec', 'wrong'), ('chcon', 'return 0', 'return 1'),
                              ('mount', 'cp "$3" "$4"', 'return 1'), ('permissive', 'Enforcing', 'Permissive'),
                              ('corrupt', 'cp "$3" "$4"', 'echo damaged > "$4"')]:
            if case == key:
                mock = mock.replace(old, new)
        script = root / 'post-mount.sh'
        script.write_text(mock + (SCRIPTS / script.name).read_text().replace('/system/bin/', 'fake_'))
        original = (root / 'stock').read_text()
        cmd = ['sh', str(script)]
        proc = subprocess.run(cmd, cwd=root)
        if case != 'ok':
            self.assertEqual((root / 'stock').read_text(), original)
            return
        self.assertEqual(proc.returncode, 0)
        self.assertEqual((root / 'stock').read_text(), 'candidate\n')
        self.assertFalse((root / 'armed').exists())
        (root / 'disable').unlink()
        (root / 'stock').write_text(original)
        subprocess.run(cmd, cwd=root, check=True)
        self.assertEqual((root / 'stock').read_text(), original)

import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import brotli
import recovery


class RecoveryTest(unittest.TestCase):
    def test_colab_sources(self):
        folder = Path(__file__).parent
        notebook = json.loads((folder / 'Surya_MIUI_Camera.ipynb').read_text())
        cells = [c for c in notebook['cells'] if c['cell_type'] == 'code']
        self.assertEqual(len(cells), 1)
        code = ''.join(cells[0]['source'])
        compile(code, 'colab', 'exec')
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            env = {'work': work, 'subprocess': subprocess}
            exec(code[code.index('def run_step'):code.index('if not module.exists():')], env)
            for name in ('build.py', 'recovery.py'):
                self.assertEqual((work / name).read_bytes(), (folder / name).read_bytes())
            with self.assertRaisesRegex(RuntimeError, 'kode 2.*diagnostic'):
                env['run_step']('Test', [sys.executable, '-c',
                                        'import sys; print("diagnostic", file=sys.stderr); sys.exit(2)'])

    def test_bad_transfer_list(self):
        for entry in ('move 0 2,0,1', 'new 2,1,0', 'new 2,0', 'new 2,0,9999999'):
            with self.assertRaises(ValueError):
                list(recovery.parse_ranges('4\n1\n0\n0\n' + entry))

    def test_wrong_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            rom = Path(tmp) / 'fake.zip'
            rom.write_bytes(b'not a ROM')
            with self.assertRaisesRegex(ValueError, 'pinned'):
                recovery.get_rom(rom)

    def test_full_ota(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / 'tree/system'
            folder = root / 'priv-app/MiuiCamera'
            folder.mkdir(parents=True)
            (root / 'build.prop').write_text('ro.product.system.device=surya\n')
            apk = folder / 'MiuiCamera.apk'
            with ZipFile(apk, 'w') as files:
                files.writestr('AndroidManifest.xml', b'com.android.camera')
                files.writestr('lib/arm64-v8a/libtest.so', b'\x7fELF\x02\x01' + bytes(12) + b'\xb7\0')
            image = base / 'system.img'
            image.touch()
            subprocess.run(['/usr/sbin/mkfs.ext4', '-q', '-F', '-d', str(root.parent),
                            str(image), '16M'], check=True)
            raw = image.read_bytes()
            for compressed in (False, True):
                with self.subTest(compressed=compressed):
                    buf = io.BytesIO()
                    with ZipFile(buf, 'w') as ota:
                        ota.writestr('system.transfer.list', '4\n4096\n0\n0\nnew 4,0,11,11,4096\n')
                        if compressed:
                            ota.writestr('system.new.dat.br', brotli.compress(raw, quality=1))
                        else:
                            ota.writestr('system.new.dat', raw)
                    out = base / f'test-{compressed}.zip'
                    rom = base / 'rom.zip'
                    rom.write_bytes(buf.getvalue())
                    with patch.object(recovery, 'MD5', hashlib.md5(buf.getvalue()).hexdigest()):
                        recovery.get_rom(rom)
                        recovery.package(rom, out)
                    with ZipFile(out) as mod:
                        self.assertEqual(mod.read(recovery.build.APP + '/SuryaMiuiCamera.apk'), apk.read_bytes())


if __name__ == '__main__':
    unittest.main()

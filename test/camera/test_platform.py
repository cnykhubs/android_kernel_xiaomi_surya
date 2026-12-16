# SPDX-License-Identifier: Apache-2.0
import subprocess
import tempfile
import unittest
from pathlib import Path

import elf_check
import prepare


class PlatformChecks(unittest.TestCase):
    def test_manifest(self):
        root = prepare.manifest()
        paths = {p.get('path', p.get('name')): p.get('revision') for p in root.findall('project')}
        self.assertEqual(len(paths), 1145)
        self.assertEqual(paths['vendor/xiaomi/surya'], prepare.REV)
        self.assertEqual(paths['frameworks/av'], 'c312a7accf37b3651974b6aac5a85a097705b82f')
        self.assertEqual(len(root.findall('project/linkfile')), 36)

    def test_no_wrong_vendor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / next(iter(prepare.BLOBS))).write_bytes(b'not the expected build')
            with self.assertRaisesRegex(ValueError, 'Unexpected contents'):
                prepare.verify_vendor(path)

    def test_stock(self):
        stock = elf_check.reference()
        self.assertEqual(len(stock['needed']), 57)
        self.assertEqual(len(stock['imports']), 1392)
        self.assertEqual(stock['build_id'], '9bd779a9f799a80f82ccc76ad427646b')
        elf_check.compare(stock, stock)

    def test_incompatible_elf(self):
        ref = dict(needed=['a', 'b'], imports=['existing@V1'])
        for change in [dict(needed=['b', 'a']), dict(needed=['a']),
                       dict(imports=['existing@V2']), dict(imports=['new'])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                elf_check.compare(ref, {**ref, **change})

    def test_patched_stock_comparison_without_baseline(self):
        stock = dict(needed=['liba.so'], imports=['FUNC GLOBAL f@V1'], sha256='stock')
        candidate = dict(stock, sha256='candidate')
        marker = (b'Rejecting unstable surya QCFA'
                  b'Surya test: passing exact vendor-listed full-size JPEG without rounding')
        elf_check.validate_patched(stock, candidate, marker)
        with self.assertRaisesRegex(ValueError, 'matches stock'):
            elf_check.validate_patched(stock, stock, marker)
        with self.assertRaisesRegex(ValueError, 'marker missing'):
            elf_check.validate_patched(stock, candidate, b'no guard')
        with self.assertRaisesRegex(ValueError, 'new imports'):
            elf_check.validate_patched(stock, dict(candidate, imports=['FUNC GLOBAL other@V1']), marker)
        with self.assertRaisesRegex(ValueError, 'load order differ'):
            elf_check.validate_patched(stock, dict(candidate, needed=['other.so']), marker)
        with self.assertRaisesRegex(ValueError, 'did not change'):
            elf_check.validate_patched(stock, candidate, marker, candidate)

    def test_missing_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'results'
            proc = subprocess.run([prepare.HERE / 'build-platform.sh', tmp, output],
                                  capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('Missing LineageOS', proc.stderr)
            self.assertFalse(output.exists())

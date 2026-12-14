# SPDX-License-Identifier: Apache-2.0
import hashlib
import tempfile
import unittest
from pathlib import Path

import verify_radio


class RadioCheck(unittest.TestCase):
    def test_valid_and_pointer_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'radio').mkdir()
            data = b'firmware test fixture'
            (root / 'radio' / 'test.bin').write_bytes(data)
            sha = hashlib.sha1(data).hexdigest()
            (root / 'Android.mk').write_text(f'$(call add-radio-file-sha1-checked,radio/test.bin,{sha})\n')
            verify_radio.verify(root)
            (root / 'radio' / 'test.bin').write_bytes(b'version https://git-lfs.github.com/spec/v1\n')
            with self.assertRaisesRegex(ValueError, 'SHA-1 mismatch'):
                verify_radio.verify(root)

    def test_empty_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'Android.mk').write_text('')
            with self.assertRaises(ValueError):
                verify_radio.verify(root)

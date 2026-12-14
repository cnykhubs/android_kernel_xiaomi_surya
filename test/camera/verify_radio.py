#!/usr/bin/env python3
"""Verify every pinned vendor radio file against its Android.mk SHA-1."""
import hashlib
import re
import sys
from pathlib import Path

PATTERN = re.compile(r'^\$\(call add-radio-file-sha1-checked,(radio/[A-Za-z0-9_.-]+),([0-9a-f]{40})\)$', re.M)


def verify(vendor):
    entries = PATTERN.findall((vendor / 'Android.mk').read_text())
    if not entries or len({name for name, _ in entries}) != len(entries):
        raise ValueError('Missing or duplicate radio SHA-1 entries')
    for relative, expected in entries:
        path = vendor / relative
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Missing or unsafe radio file: {relative}')
        digest = hashlib.sha1()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        if digest.hexdigest() != expected:
            raise ValueError(f'Radio SHA-1 mismatch: {relative}')
    print(f'Verified {len(entries)} vendor radio files against Android.mk')


if __name__ == '__main__':
    verify(Path(sys.argv[1]))

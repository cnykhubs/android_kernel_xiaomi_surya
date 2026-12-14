#!/usr/bin/env python3
"""Limit source discovery to omit selected framework test graphs on CI only.

The directories and their contents remain intact. Missing production inputs
must still fail the target build; this is not a general Android build tree.
"""
import sys
from pathlib import Path

# Explicit allowlist, not a name-based recursive deletion. In particular do not
# exclude system/tools/aidl/tests: production AIDL modules may reference it.
EXCLUDED = ('frameworks/base/tests', 'frameworks/base/core/tests', 'art/test')


def prune(root, report):
    root = root.resolve(strict=True)
    paths = []
    for relative in EXCLUDED:
        directory = root / relative
        if not directory.is_dir() or directory.is_symlink() or not directory.resolve().is_relative_to(root):
            raise ValueError(f'Missing or unsafe test directory: {relative}')
        marker = directory / '.find-ignore'
        if marker.exists() or marker.is_symlink():
            raise ValueError(f'Existing finder marker: {marker}')
        paths.append((relative, directory, marker))
    lines = []
    for relative, directory, marker in paths:
        count = sum(1 for _ in directory.rglob('Android.bp'))
        with marker.open('x') as handle:
            handle.write('CameraService reduced CI graph; test data remains intact.\n')
        lines.append(f'{relative}: {count} Android.bp files excluded from source discovery')
    report.write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('usage: prune_graph.py ANDROID_ROOT REPORT')
    prune(Path(sys.argv[1]), Path(sys.argv[2]))

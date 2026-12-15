#!/usr/bin/env python3
"""No root or Android device required; this does not validate SELinux policy."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HELPER = Path(__file__).resolve().parent / 'mount-safety.sh'

class MountSafety(unittest.TestCase):
    def test_mountinfo_and_namespaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'mountinfo'
            target = '/system/bin/cameraserver'
            def accepts(content):
                file.write_text(content)
                return subprocess.run(['sh', '-c', '. "$1"; safe_mount_flags "$2" "$3"',
                                       'sh', str(HELPER), str(file), target]).returncode == 0
            safe = f'42 7 0:1 /candidate {target} rw,relatime - tmpfs tmpfs rw\n'
            self.assertTrue(accepts(safe))
            self.assertFalse(accepts(safe.replace('rw,relatime', 'rw,nosuid,relatime')))
            self.assertFalse(accepts(safe.replace('rw,relatime', 'rw,noexec,relatime')))
            self.assertFalse(accepts(''))
            self.assertFalse(accepts(safe + safe))
            self.assertFalse(accepts(safe.replace(target, '/system/bin/other')))
            for args, expected in [(['mnt:[1]', 'mnt:[1]', 'user:[2]', 'user:[2]'], 0),
                                   (['mnt:[1]', 'mnt:[2]', 'user:[2]', 'user:[2]'], 1),
                                   (['mnt:[1]', 'mnt:[1]', 'user:[1]', 'user:[2]'], 1),
                                   (['', '', 'user:[2]', 'user:[2]'], 1)]:
                result = subprocess.run(['sh', '-c', '. "$1"; shift; same_namespaces "$@"',
                                         'sh', str(HELPER), *args])
                self.assertEqual(result.returncode == 0, expected == 0)

    def test_observed_trial_mount_is_rejected(self):
        # Device log: the bound executable inherited nosuid from /data.
        line = ('204 33 259:0 /adb/modules/surya_camera_service_trial/candidate '
                '/system/bin/cameraserver rw,nosuid,nodev,noatime shared:37 '
                '- f2fs /dev/block/sda16 rw,seclabel\n')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'mountinfo'
            path.write_text(line)
            result = subprocess.run(['sh', '-c', '. "$1"; safe_mount_flags "$2" "$3"',
                                     'sh', str(HELPER), str(path), '/system/bin/cameraserver'])
            self.assertNotEqual(result.returncode, 0)

    def test_real_bind_flags_in_disposable_namespace(self):
        if subprocess.run(['sh', '-c', 'command -v unshare >/dev/null && unshare -Urnm true'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
            self.skipTest('unprivileged mount namespaces unavailable')
        code = r'''
set -eu
. "$1"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
mkdir "$d/nosuid" "$d/safe" "$d/dst"
mount -t tmpfs -o nosuid tmpfs "$d/nosuid"
mount -t tmpfs -o suid tmpfs "$d/safe"
echo value > "$d/nosuid/src"; echo value > "$d/safe/src"; touch "$d/dst/file"
mount --bind "$d/nosuid/src" "$d/dst/file"
if safe_mount_flags /proc/self/mountinfo "$d/dst/file"; then exit 1; fi
umount "$d/dst/file"
mount --bind "$d/safe/src" "$d/dst/file"
safe_mount_flags /proc/self/mountinfo "$d/dst/file"
umount "$d/dst/file"
umount "$d/nosuid"; umount "$d/safe"
'''
        subprocess.run(['unshare', '-Urnm', 'sh', '-c', code, 'sh', str(HELPER)], check=True,
                       env={**os.environ, 'LC_ALL': 'C'})

if __name__ == '__main__':
    unittest.main()

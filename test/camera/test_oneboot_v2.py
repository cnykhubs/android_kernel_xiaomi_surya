#!/usr/bin/env python3
"""Host simulation: no SELinux, Android init, actual device, or camera HAL."""
import hashlib
import os
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE / 'oneboot-v2'

MOCK = r'''
KSU=true
server="$ROOT/server"
payload=PAYLOAD
compatible() { [ "$CASE" != incompatible ]; }
getprop() {
  case "$1" in
    init.svc.cameraserver) [ "$CASE" = running ] && echo running || echo stopped ;;
  esac
}
readlink() {
  if [ "$CASE" = namespace ] && [ "$1" = /proc/self/ns/mnt ]; then echo 'mnt:[2]'; else echo 'mnt:[1]'; fi
}
zcat() { [ "$CASE" = userns ] && echo 'CONFIG_USER_NS=y' || echo '# CONFIG_USER_NS is not set'; }
digest() {
  if [ "$CASE" = hash ] && [ "$1" = "$SCRATCH/cameraserver" ]; then echo wrong; return; fi
  if [ "$CASE" = init_hash ] && [ "$1" = "$ROOT/initserver" ]; then echo wrong; return; fi
  grep -q payload "$1" && echo PAYLOAD || echo STOCK
}
fake_ls() { [ "$CASE" = context ] && echo wrong || echo u:object_r:cameraserver_exec:s0; }
fake_chcon() { [ "$CASE" != chcon ]; }
fake_mount() {
  case "$*" in
    *' -t tmpfs '*|'-t tmpfs '*)
      [ "$CASE" != mount_fail ] || return 1
      [ "$CASE" = scratch_hidden ] || echo "10 9 0:1 / $SCRATCH rw,relatime - tmpfs tmpfs rw" >> "$INFO" ;;
    *'-o bind '*)
      [ "$CASE" != bind_fail ] || return 1
      flags=rw,relatime
      device=0:1
      [ "$CASE" != other_device ] || device=0:2
      [ "$CASE" != nosuid ] || flags=rw,nosuid,relatime
      [ "$CASE" = bind_hidden ] || echo "11 9 $device /cameraserver $server $flags - tmpfs tmpfs rw" >> "$INFO"
      cp "$SCRATCH/cameraserver" "$ROOT/initserver" ;;
    *) return 1;;
  esac
}
fake_umount() {
  awk -v p="$1" '$5 != p' "$INFO" > "$INFO.tmp" && mv "$INFO.tmp" "$INFO"
  [ "$1" != "$server" ] || echo stock > "$ROOT/initserver"
}
'''


class OneBootV2(unittest.TestCase):
    def test_package_rejects_unverified_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'patched').write_bytes(b'not an approved candidate')
            result = subprocess.run([sys.executable, str(HERE / 'package_v2.py'), str(root)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(list(root.glob('*.zip')))

    def test_guard_rejects_armed_old_trials(self):
        for blocked in ('none', 'old', 'pending', 'qcfa', 'qcfa_pending'):
            with self.subTest(blocked=blocked), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                for name in ('server', 'candidate', 'config'):
                    (root / name).write_text(name + '\n')
                marker = {'old': 'modules/surya_camera_service_trial/armed',
                          'pending': 'modules_update/surya_camera_service_trial/armed',
                          'qcfa': 'modules/surya_qcfa_probe/armed',
                          'qcfa_pending': 'modules_update/surya_qcfa_probe/armed'}.get(blocked)
                if marker:
                    (root / marker).parent.mkdir(parents=True)
                    (root / marker).touch()
                sha = lambda value: hashlib.sha256((value + '\n').encode()).hexdigest()
                guard = (SCRIPTS / 'guard.sh').read_text()
                for old, new in [('/system/bin/cameraserver', str(root / 'server')),
                                 ('/vendor/etc/camera/camxoverridesettings.txt', str(root / 'config')),
                                 ('/data/adb/', str(root) + '/'),
                                 ('c981ef97bba5eec1574374c1cd968145a23b5f3653b2d453e755c779a280c0fd', sha('server')),
                                 ('f5a6dcb29b8a27e011cac3acae6eda0ab2399202c5e74408a766e934f13ac27b', sha('config')),
                                 ('@PAYLOAD_SHA256@', sha('candidate'))]:
                    guard = guard.replace(old, new)
                (root / 'guard.sh').write_text(guard)
                code = r'''
KSU=true
getprop() { case "$1" in
  ro.product.device) echo surya;; ro.lineage.version) echo 22.2-20261207-NIGHTLY-surya;;
  ro.vendor.build.version.incremental) echo df90a68016;; ro.build.version.sdk) echo 35;; esac; }
getenforce() { echo Enforcing; }
. "$1/guard.sh"
compatible "$1"
'''
                result = subprocess.run(['sh', '-c', code, 'sh', str(root)])
                self.assertEqual(result.returncode == 0, blocked == 'none')

    def test_script_cases(self):
        cases = ('ok', 'incompatible', 'userns', 'namespace', 'running', 'context', 'mount_fail',
                 'scratch_hidden', 'chcon', 'hash', 'bind_fail', 'nosuid', 'bind_hidden',
                 'init_hash', 'other_device', 'existing_target', 'existing_scratch')
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / 'candidate').write_text('payload\n')
                (root / 'server').write_text('stock\n')
                (root / 'initserver').write_text('stock\n')
                (root / 'armed').touch()
                scratch = root / 'scratch'
                if case == 'existing_scratch':
                    scratch.mkdir()
                info = root / 'mountinfo'
                info.write_text((f'1 0 0:1 / {root / "server"} rw - tmpfs tmpfs rw\n'
                                 if case == 'existing_target' else ''))
                (root / 'guard.sh').write_text(MOCK)
                (root / 'mount-safety.sh').write_text((SCRIPTS / 'mount-safety.sh').read_text())
                script = (SCRIPTS / 'post-mount.sh').read_text()
                for old, new in [('/proc/1/root/system/bin/cameraserver', str(root / 'initserver')),
                                 ('/proc/1/mountinfo', str(info)),
                                 ('/dev/.surya_cameraserver_trial_v2', str(scratch)),
                                 ('/system/bin/mount', 'fake_mount'), ('/system/bin/umount', 'fake_umount'),
                                 ('/system/bin/ls', 'fake_ls'), ('/system/bin/chcon', 'fake_chcon')]:
                    script = script.replace(old, new)
                script_path = root / 'post-mount.sh'
                script_path.write_text(script)
                env = dict(os.environ, ROOT=str(root), SCRATCH=str(scratch), INFO=str(info), CASE=case)
                result = subprocess.run(['sh', str(script_path)], cwd=root, env=env, capture_output=True, text=True)
                self.assertTrue((root / 'disable').exists())
                self.assertFalse((root / 'armed').exists())
                if case == 'ok':
                    self.assertEqual(result.returncode, 0)
                    self.assertIn('runtime camera operation is not verified', (root / 'status.txt').read_text())
                    self.assertEqual((root / 'initserver').read_text(), 'payload\n')
                else:
                    self.assertEqual((root / 'initserver').read_text(), 'stock\n')
                    if case not in ('existing_target',):
                        self.assertFalse(info.read_text(), f'{case}: leaked simulated mount')


    def test_real_tmpfs_bind_in_disposable_namespace(self):
        check = subprocess.run(['unshare', '-Urnm', 'true'], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
        if check.returncode:
            self.skipTest('unprivileged mount namespaces unavailable')
        script = r'''
set -eu
. "$1"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
mkdir "$d/scratch" "$d/target"
mount -t tmpfs -o suid,mode=0700,size=1m tmpfs "$d/scratch"
printf payload > "$d/scratch/cameraserver"
touch "$d/target/server"
mount --bind "$d/scratch/cameraserver" "$d/target/server"
safe_mount_flags /proc/self/mountinfo "$d/scratch"
safe_mount_flags /proc/self/mountinfo "$d/target/server"
same_tmpfs_mount /proc/self/mountinfo "$d/scratch" "$d/target/server"
umount "$d/target/server"
umount "$d/scratch"
'''
        subprocess.run(['unshare', '-Urnm', 'sh', '-c', script, 'sh',
                        str(SCRIPTS / 'mount-safety.sh')], check=True)

if __name__ == '__main__':
    unittest.main()

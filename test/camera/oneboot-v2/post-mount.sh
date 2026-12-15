#!/system/bin/sh
# Experimental, not yet tested on a device. Does not alter SELinux policy or /data flags.
cd "${0%/*}" || exit 1
umask 077
[ -f armed ] && [ ! -e disable ] || exit 0
touch disable && rm armed || exit 1
exec >status.txt 2>&1
. ./guard.sh || exit 1
. ./mount-safety.sh || exit 1
compatible "$PWD" || { echo 'Skipped: incompatible environment'; exit 0; }
# A disabled USER_NS makes the kernel current_in_userns() condition unambiguous.
# Missing or unreadable config fails closed; never infer it from missing symlinks.
if ! zcat /proc/config.gz 2>/dev/null | grep -Fxq '# CONFIG_USER_NS is not set'; then
    echo 'Skipped: user-namespace kernel configuration is unverified'; exit 0
fi
# A different mount namespace cannot guarantee that a cleanup unmount
# propagates back to init. If in doubt, do not mount anything.
init_ns=$(readlink /proc/1/ns/mnt) || { echo 'Skipped: cannot inspect init mount namespace'; exit 0; }
self_ns=$(readlink /proc/self/ns/mnt) || { echo 'Skipped: cannot inspect script mount namespace'; exit 0; }
[ -n "$init_ns" ] && [ "$init_ns" = "$self_ns" ] || {
    echo 'Skipped: post-mount runs in a different mount namespace'; exit 0;
}
case "$(getprop init.svc.cameraserver)" in
    ''|stopped) ;;
    *) echo 'Skipped: cameraserver already started'; exit 0 ;;
esac
# Do not stack a bind mount over an existing file mount in init's namespace.
if awk -v p="$server" '$5 == p { found=1 } END { exit !found }' /proc/1/mountinfo; then
    echo 'Skipped: cameraserver is already a mountpoint'; exit 0
fi
ctx=$(/system/bin/ls -Zd "$server" | awk '{print $1}')
[ "$ctx" = u:object_r:cameraserver_exec:s0 ] || { echo 'Skipped: unexpected stock label'; exit 0; }
scratch=/dev/.surya_cameraserver_trial_v2
[ ! -e "$scratch" ] && [ ! -L "$scratch" ] || { echo 'Skipped: scratch path exists'; exit 0; }
mkdir -m 0700 "$scratch" || exit 1
scratch_mounted=0
bound=0
cleanup() {
    if [ "$bound" = 1 ]; then /system/bin/umount "$server" || echo 'ERROR: could not unmount target'; fi
    if [ "$scratch_mounted" = 1 ]; then /system/bin/umount "$scratch" || echo 'ERROR: could not unmount scratch'; fi
    rmdir "$scratch" 2>/dev/null || true
}
trap cleanup EXIT
# This is a separate, root-only volatile mount. Never remount /data or alter its flags.
/system/bin/mount -t tmpfs -o suid,mode=0700,size=32m tmpfs "$scratch" || exit 1
scratch_mounted=1
safe_mount_flags /proc/1/mountinfo "$scratch" || { echo 'Skipped: init cannot see a safe scratch mount'; exit 1; }
cp candidate "$scratch/cameraserver" && chmod 0555 "$scratch/cameraserver" || exit 1
/system/bin/chcon "$ctx" "$scratch/cameraserver" || exit 1
[ "$(/system/bin/ls -Zd "$scratch/cameraserver" | awk '{print $1}')" = "$ctx" ] || exit 1
[ "$(digest "$scratch/cameraserver")" = "$payload" ] || exit 1
case "$(getprop init.svc.cameraserver)" in ''|stopped) ;; *) echo 'Skipped: cameraserver started'; exit 1;; esac
/system/bin/mount -o bind "$scratch/cameraserver" "$server" || exit 1
bound=1
# Check what init sees, not the potentially different script mount namespace.
safe_mount_flags /proc/1/mountinfo "$server" || { echo 'Skipped: unsafe or invisible bind in init'; exit 1; }
same_tmpfs_mount /proc/1/mountinfo "$scratch" "$server" || { echo 'Skipped: bind is not the verified temporary filesystem'; exit 1; }
[ "$(digest /proc/1/root/system/bin/cameraserver)" = "$payload" ] || { echo 'Skipped: init sees different binary'; exit 1; }
trap - EXIT
echo 'One-boot overlay passed mount checks; runtime camera operation is not verified.'

#!/system/bin/sh
cd "${0%/*}" || exit 1
umask 077
[ -f armed ] && [ ! -e disable ] || exit 0
touch disable && rm armed || exit 1
exec >status.txt 2>&1
. ./guard.sh || exit 1
compatible "$PWD" || { echo 'Skipped: incompatible environment'; exit 0; }
case "$(getprop init.svc.cameraserver)" in
    ''|stopped) ;;
    *) echo 'Skipped: cameraserver already started'; exit 0 ;;
esac
ctx=$(/system/bin/ls -Zd "$server" | awk '{print $1}')
[ "$ctx" = u:object_r:cameraserver_exec:s0 ] || { echo 'Skipped: unexpected label'; exit 0; }
chmod 0555 candidate && /system/bin/chcon "$ctx" candidate || exit 1
/system/bin/mount -o bind "$PWD/candidate" "$server" || exit 1
if [ "$(digest "$server")" != "$payload" ]; then
    /system/bin/umount "$server"
    echo 'Failed: mounted hash differs'
    exit 1
fi
echo 'One-boot overlay mounted. Reboot to restore stock.'

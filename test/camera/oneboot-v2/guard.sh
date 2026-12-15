#!/system/bin/sh
server=/system/bin/cameraserver
stock=c981ef97bba5eec1574374c1cd968145a23b5f3653b2d453e755c779a280c0fd
payload=@PAYLOAD_SHA256@
digest() {
    local result
    result=$(sha256sum "$1" 2>/dev/null) || return 1
    echo "${result%% *}"
}
compatible() {
    [ "$KSU" = true ] && [ -z "$KSU_LATE_LOAD" ] &&
    [ "$(getenforce)" = Enforcing ] &&
    [ "$(getprop ro.product.device)" = surya ] &&
    [ "$(getprop ro.lineage.version)" = 22.2-20261207-NIGHTLY-surya ] &&
    [ "$(getprop ro.vendor.build.version.incremental)" = df90a68016 ] &&
    [ "$(getprop ro.build.version.sdk)" = 35 ] &&
    [ -f "$server" ] && [ ! -L "$server" ] && [ "$(digest "$server")" = "$stock" ] &&
    [ -f "$1/candidate" ] && [ ! -L "$1/candidate" ] &&
    [ "$(digest "$1/candidate")" = "$payload" ] && [ "$payload" != "$stock" ] &&
    [ "$(digest /vendor/etc/camera/camxoverridesettings.txt)" = f5a6dcb29b8a27e011cac3acae6eda0ab2399202c5e74408a766e934f13ac27b ] &&
    [ ! -e /data/adb/modules/surya_camera_service_trial/armed ] &&
    [ ! -e /data/adb/modules_update/surya_camera_service_trial/armed ] &&
    [ ! -e /data/adb/modules/surya_qcfa_probe/armed ] &&
    [ ! -e /data/adb/modules_update/surya_qcfa_probe/armed ]
}

# AnyKernel3 installer for POCO X3 NFC (surya)
# Based on AnyKernel3 by osm0sis @ xda-developers (see LICENSE).
properties() { '
kernel.string=Surya 4.14 - KernelSU Next
do.devicecheck=1
do.modules=0
do.systemless=0
do.cleanup=1
do.cleanuponabort=1
device.name1=surya
supported.versions=
supported.patchlevels=
supported.vendorpatchlevels=
'; }

BLOCK=boot
IS_SLOT_DEVICE=0
RAMDISK_COMPRESSION=auto
PATCH_VBMETA_FLAG=0

. tools/ak3-core.sh

# LineageOS Surya vendor init overrides the kernel's Zstd default with LZ4.
# Patch the exact vendor rule before flashing; never touch a live ZRAM device.
patch_vendor_zram_algorithm() {
    local target backup tmp matches

    target=/vendor/etc/init/hw/init.target.rc
    backup=${target}.arena-backup

    if ! grep -q ' /vendor ' /proc/mounts; then
        mount /vendor || abort "Could not mount /vendor; refusing vendor patch."
    fi
    [ -f "$target" ] || abort "Missing $target; refusing to patch an unknown vendor image."
    if ! awk '$2 == "/vendor" && $4 ~ /(^|,)rw(,|$)/ { found=1 } END { exit !found }' /proc/mounts; then
        mount -o remount,rw /vendor || abort "/vendor cannot be remounted read-write."
    fi
    awk '$2 == "/vendor" && $4 ~ /(^|,)rw(,|$)/ { found=1 } END { exit !found }' /proc/mounts ||
        abort "/vendor is not mounted read-write; refusing vendor patch."

    matches=$(grep -cE '^[[:space:]]*write[[:space:]]+/sys/block/zram0/comp_algorithm[[:space:]]+lz4[[:space:]]*$' "$target" || true)
    if [ "$matches" -eq 0 ] && grep -qE '^[[:space:]]*write[[:space:]]+/sys/block/zram0/comp_algorithm[[:space:]]+zstd[[:space:]]*$' "$target"; then
        ui_print "- Vendor init already selects Zstd."
        return 0
    fi
    [ "$matches" -eq 1 ] || abort "Expected exactly one LZ4 ZRAM rule in $target; found $matches."

    [ -e "$backup" ] || cp -p "$target" "$backup" || abort "Could not back up vendor init file."
    tmp=${target}.arena-tmp.$$
    sed -E 's@^([[:space:]]*write[[:space:]]+/sys/block/zram0/comp_algorithm[[:space:]]+)lz4([[:space:]]*)$@\1zstd\2@' "$target" > "$tmp" || {
        rm -f "$tmp"
        abort "Could not prepare vendor init patch."
    }
    grep -qE '^[[:space:]]*write[[:space:]]+/sys/block/zram0/comp_algorithm[[:space:]]+zstd[[:space:]]*$' "$tmp" || {
        rm -f "$tmp"
        abort "Prepared vendor init patch did not validate."
    }
    cat "$tmp" > "$target" || {
        cp -p "$backup" "$target"
        rm -f "$tmp"
        abort "Could not write vendor init file; attempted to restore backup."
    }
    rm -f "$tmp"
    ui_print "- Vendor init now selects Zstd (backup: ${backup})."
}

# Surya uses its device DTB in the v2 boot image and a separate DTBO partition.
# Preserve the ramdisk, then flash the matching Surya DTBO table image.
split_boot
[ -s "$SPLITIMG/dtb" ] || abort "Expected a separate DTB in boot. Aborting."
[ -s "$AKHOME/dtbo.img" ] || abort "Expected a Surya dtbo.img. Aborting."
patch_vendor_zram_algorithm
flash_boot
flash_generic dtbo

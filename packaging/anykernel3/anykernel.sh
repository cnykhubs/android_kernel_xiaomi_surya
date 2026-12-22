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
# Patch it only when vendor is writable; never touch a live ZRAM device.
# A read-only vendor is non-fatal: flash the kernel but clearly warn LZ4 remains.
patch_vendor_zram_algorithm() {
    local target backup tmp matches

    target=/vendor/etc/init/hw/init.target.rc
    backup=${target}.arena-backup

    if ! grep -q ' /vendor ' /proc/mounts; then
        mount /vendor || {
            ui_print "! Could not mount /vendor; skipping the Zstd vendor patch."
            return 1
        }
    fi
    if ! awk '$2 == "/vendor" && $4 ~ /(^|,)rw(,|$)/ { found=1 } END { exit !found }' /proc/mounts; then
        mount -o remount,rw /vendor || {
            ui_print "! /vendor is read-only; skipping the Zstd vendor patch."
            return 1
        }
    fi
    awk '$2 == "/vendor" && $4 ~ /(^|,)rw(,|$)/ { found=1 } END { exit !found }' /proc/mounts || {
        ui_print "! /vendor is not writable; skipping the Zstd vendor patch."
        return 1
    }
    [ -f "$target" ] || {
        ui_print "! Missing $target; skipping the Zstd vendor patch."
        return 1
    }

    matches=$(grep -cE '^[[:space:]]*write[[:space:]]+/sys/block/zram0/comp_algorithm[[:space:]]+lz4[[:space:]]*$' "$target" || true)
    if [ "$matches" -eq 0 ] && grep -qE '^[[:space:]]*write[[:space:]]+/sys/block/zram0/comp_algorithm[[:space:]]+zstd[[:space:]]*$' "$target"; then
        ui_print "- Vendor init already selects Zstd."
        return 0
    fi
    [ "$matches" -eq 1 ] || {
        ui_print "! Expected one LZ4 ZRAM rule; found $matches. Skipping vendor patch."
        return 1
    }

    [ -e "$backup" ] || cp -p "$target" "$backup" || {
        ui_print "! Could not back up vendor init; skipping vendor patch."
        return 1
    }
    tmp=${target}.arena-tmp.$$
    sed -E 's@^([[:space:]]*write[[:space:]]+/sys/block/zram0/comp_algorithm[[:space:]]+)lz4([[:space:]]*)$@\1zstd\2@' "$target" > "$tmp" || {
        rm -f "$tmp"
        ui_print "! Could not prepare vendor init patch; skipping vendor patch."
        return 1
    }
    grep -qE '^[[:space:]]*write[[:space:]]+/sys/block/zram0/comp_algorithm[[:space:]]+zstd[[:space:]]*$' "$tmp" || {
        rm -f "$tmp"
        ui_print "! Prepared vendor init patch failed validation; skipping vendor patch."
        return 1
    }
    cat "$tmp" > "$target" || {
        if cp -p "$backup" "$target"; then
            rm -f "$tmp"
            abort "Vendor patch write failed; original file restored, aborting flash."
        fi
        rm -f "$tmp"
        abort "Vendor patch write and rollback both failed; aborting for safety."
    }
    rm -f "$tmp"
    ui_print "- Vendor init now selects Zstd (backup: ${backup})."
    return 0
}

# Install a reversible KernelSU service module that restores root write access
# to CPUFreq governor sysfs nodes after ueventd applies its read-only defaults.
install_cpufreq_governor_module() {
    local module_dir payload

    payload=$AKHOME/cpufreq-governor-access
    module_dir=/data/adb/modules/surya_cpufreq_governor_access

    [ -d /data/adb/modules ] || {
        ui_print "! KernelSU module directory unavailable; skipping governor access module."
        return 1
    }
    [ -s "$payload/module.prop" ] && [ -s "$payload/service.sh" ] || {
        ui_print "! KernelSU governor module payload missing; skipping module install."
        return 1
    }
    mkdir -p "$module_dir" || {
        ui_print "! Cannot create KernelSU module directory; skipping module install."
        return 1
    }
    cp "$payload/module.prop" "$payload/service.sh" "$module_dir/" || {
        ui_print "! Cannot copy KernelSU module files; skipping module install."
        return 1
    }
    chmod 0755 "$module_dir/service.sh" || {
        ui_print "! Cannot mark KernelSU service executable; skipping module install."
        return 1
    }
    [ -e "$module_dir/skip_mount" ] || : > "$module_dir/skip_mount"
    ui_print "- KernelSU CPUFreq governor-access module installed."
    return 0
}

# Surya uses its device DTB in the v2 boot image and a separate DTBO partition.
# Preserve the ramdisk, then flash the matching Surya DTBO table image.
split_boot
[ -s "$SPLITIMG/dtb" ] || abort "Expected a separate DTB in boot. Aborting."
[ -s "$AKHOME/dtbo.img" ] || abort "Expected a Surya dtbo.img. Aborting."
patch_vendor_zram_algorithm || ui_print "! Kernel flash continues; ZRAM will likely remain on LZ4."
flash_boot
flash_generic dtbo
install_cpufreq_governor_module || ui_print "! Install the governor-access module manually via KernelSU if desired."

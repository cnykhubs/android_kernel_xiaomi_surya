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

# LineageOS surya uses a separate DTB in the v2 boot image. Keep the
# existing ramdisk and leave the standalone DTBO partition untouched.
split_boot
[ -s "$SPLITIMG/dtb" ] || abort "Expected a separate DTB in boot. Aborting."
flash_boot

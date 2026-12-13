#!/usr/bin/env python3
"""Build a KernelSU Next module for the Surya MIUI Camera on Android 15.

The module is a *systemless app layer*: it mounts the stock MIUI Camera APK,
its app-local ARM64/ARM native libraries, the selected JNI libraries and the
device feature XML over the existing AOSP / LineageOS 22 (Android 15) system.
It intentionally never replaces global libraries, the camera HAL, the platform
framework, privileged permissions, init services or SELinux policy of the ROM.

Input is always a trusted local source: a Surya partition dump (extracted from
Android-Dumps/poco/surya) or the official Xiaomi recovery ZIP handled by
recovery.py. No Xiaomi binaries are bundled in the repository.
"""
import argparse
import hashlib
import io
from pathlib import Path
import re
import sys
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED

MODULE = 'surya_miuicamera'
APP = 'system/app/SuryaMiuiCamera'
APK = re.compile(r'(?:^|/)(?:system|product|system_ext|mi_ext)/(?:priv-app|app)/'
                 r'(?:MiuiCamera|MiCamera|Camera)/(?:MiuiCamera|MiCamera|Camera)\.apk$', re.I)
LIB = re.compile(r'lib[A-Za-z0-9_.+-]+\.so$')
# Only app-facing JNI libraries. Never replace global libraries or the camera HAL.
JNI = {'libcamera_algoup_jni.xiaomi.so', 'libcamera_mianode_jni.xiaomi.so',
       'libcamera_mi_detection.so', 'libcamera_mi_dualcam.so'}

# Install-time guard. KernelSU Next runs this with its built-in helpers
# (abort, ui_print, set_perm_recursive, getprop, pm). It refuses to shadow
# another com.android.camera package and requires Android 15 on surya.
CUSTOMIZE = '''#!/system/bin/sh
[ "$KSU" = true ] || abort "Install with KernelSU Next"
[ "$(getprop ro.build.version.sdk)" = 35 ] || abort "Android 15 required"
[ "$(getprop ro.product.device)" = surya ] || abort "Only for POCO X3 NFC (surya)"
pm list packages android 2>/dev/null | grep -qx 'package:android' || abort "Install in KernelSU Next after Android finishes booting"
case "$(pm path com.android.camera 2>/dev/null)" in
  ""|package:/system/app/SuryaMiuiCamera/*) ;;
  *) abort "Another com.android.camera is installed; refusing to shadow it" ;;
esac
set_perm_recursive "$MODPATH/system" 0 0 0755 0644
ui_print "MIUI Camera app layer for Android 15"
ui_print "Keep the ROM camera installed as a fallback"
ui_print "A working KernelSU mount provider is required"
'''

# Properties applied systemlessly by KernelSU Next at post-fs-data. They help
# the MIUI Camera app recognise the device and enable MIUI feature gating.
# Comment out any line you do not need; see README.md for tuning.
SYSTEM_PROP = '''# Surya MIUI Camera - compatibility properties (Android 15 / LineageOS 22)
# Applied systemlessly by KernelSU Next. Tunable: remove what you do not need.

# Device identity - the app selects features and the device_features XML by this.
ro.product.device=surya
ro.product.system.device=surya
ro.product.vendor.device=surya
ro.product.odm.device=surya
ro.product.product.device=surya
ro.product.model=POCO X3 NFC
ro.product.system.model=POCO X3 NFC

# MIUI framework markers the camera app probes for feature gating only.
ro.miui.ui.version.name=V130
ro.miui.ui.version.code=13
ro.miui.version.code_time=2211130000
'''

# Baseline SELinux allow rules for Android 15 with SELinux Enforcing. KernelSU
# Next loads these automatically. Collect missing rules with: dmesg | grep avc
# The app runs in the platform_app domain (installed under /system/app).
SEPOLICY = '''# Surya MIUI Camera - baseline SELinux policy (Android 15, Enforcing)
# KernelSU Next applies these automatically. If module loading fails with a
# "permission" / "type" error, comment out the offending line, then extend the
# set from the device: dmesg | grep avc | audit2allow

# Find and talk to the camera service (cameraserver).
allow platform_app camera_service:service_manager find;
allow platform_app cameraserver:binder { call transfer };

# Access camera / video device nodes for preview and capture.
allow platform_app camera_device:chr_file { read write ioctl open getattr map };
allow platform_app video_device:chr_file { read write ioctl open getattr map };

# GPU / gralloc buffers for the camera preview.
allow platform_app gpu_device:chr_file { open read write ioctl getattr map };
allow platform_app hal_graphics_allocator_default:fd use;
'''

# Early-boot hook: make sure the overlaid native libraries are readable and
# re-assert the device identity in case system.prop was not applied early.
POST_FS_DATA = '''#!/system/bin/sh
# Early-boot hooks for the Surya MIUI Camera module (KernelSU Next).
MODDIR=${0%/*}

# Ensure the overlaid native libraries are world-readable.
find "$MODDIR/system/app/SuryaMiuiCamera/lib" -type f -name '*.so' \
    -exec chmod 0644 {} + 2>/dev/null

# Defensive: re-assert device identity if system.prop was not applied early.
resetprop ro.product.device surya 2>/dev/null
resetprop ro.product.system.device surya 2>/dev/null

# Marker so service.sh can tell post-fs-data ran.
: > "$MODDIR/post-fs-data.ran" 2>/dev/null
exit 0
'''

# Late-boot hook: optional, best-effort camera HAL restart after the module
# mounts. Off by default; enable with: resetprop persist.surya.miuicamera.restart_hal 1
SERVICE = '''#!/system/bin/sh
# Late-boot hooks for the Surya MIUI Camera module (KernelSU Next).
MODDIR=${0%/*}
LOG="$MODDIR/service.log"
{
    echo "$(date) surya_miuicamera: late boot hooks"
    if [ "$(resetprop persist.surya.miuicamera.restart_hal 2>/dev/null)" = 1 ]; then
        for svc in vendor.camera-provider-2-4 vendor.camera-provider; do
            if getprop init.svc."$svc" >/dev/null 2>&1; then
                stop "$svc" 2>/dev/null
                start "$svc" 2>/dev/null
                echo "restarted $svc"
            fi
        done
    fi
} >"$LOG" 2>&1
exit 0
'''

# Cleanup: drop the properties this module set so the ROM returns to stock.
UNINSTALL = '''#!/system/bin/sh
# Cleanup when the module is removed (KernelSU Next).
for p in \\
    ro.product.device ro.product.system.device ro.product.vendor.device \\
    ro.product.odm.device ro.product.product.device ro.product.model \\
    ro.product.system.model ro.miui.ui.version.name ro.miui.ui.version.code \\
    ro.miui.version.code_time persist.surya.miuicamera.restart_hal; do
    resetprop -d "$p" 2>/dev/null
done
rm -f "${0%/*}/service.log" "${0%/*}/post-fs-data.ran" 2>/dev/null
exit 0
'''


def build(names, read, output):
    candidates = [n for n in names if APK.search(n)]
    if len(candidates) != 1:
        raise ValueError('Expected one Camera/MiuiCamera APK in the extracted partitions; '
                         f'found {len(candidates)}. Check for Git LFS pointers or multiple builds.')
    source = candidates[0]
    folder = source.rsplit('/', 1)[0] + '/'
    if any(n.startswith(folder) and n.endswith('.apk') and n != source for n in names):
        raise ValueError('Split APK layout needs manual review')
    props = [n for n in names if re.search(r'/(?:system|product|vendor|odm|system_ext)(?:/etc)?/build\.prop$', '/' + n)]
    if not any(re.search(rb'^ro\.product\.(?:\w+\.)?device=surya\s*$', read(n), re.M) for n in props):
        raise ValueError('No Surya device marker in build.prop; use the complete Surya dump')
    apk = read(source)
    if apk.startswith(b'version https://git-lfs'):
        raise ValueError('APK is a Git LFS pointer. Download the actual LFS objects first.')
    digest = hashlib.sha256(apk).hexdigest()
    files = {f'{APP}/SuryaMiuiCamera.apk': apk}

    def add(dest, data):
        if dest in files and data != files[dest]:
            raise ValueError('Conflicting copies of ' + dest)
        files[dest] = data

    def library(arch, name, data):
        if not LIB.fullmatch(name):
            raise ValueError('Unexpected library name: ' + name)
        bits, machine = {'arm64': (2, 183), 'arm': (1, 40)}[arch]
        if (data[:6] != b'\x7fELF' + bytes([bits, 1]) or
                int.from_bytes(data[18:20], 'little') != machine):
            raise ValueError('Not an Android ARM ELF library: ' + name)
        add(f'{APP}/lib/{arch}/{name}', data)

    with ZipFile(io.BytesIO(apk)) as package:
        manifest = package.read('AndroidManifest.xml')
        if not any('com.android.camera'.encode(enc) in manifest for enc in ('utf8', 'utf-16le')):
            raise ValueError('Expected Xiaomi Camera package marker missing from APK')
        for entry in package.infolist():
            match = re.fullmatch(r'lib/(arm64-v8a|armeabi-v7a)/([^/]+\.so)', entry.filename)
            if match:
                arch = 'arm64' if match[1] == 'arm64-v8a' else 'arm'
                library(arch, match[2], package.read(entry))
    for n in sorted(names):
        if n.startswith(folder):
            match = re.fullmatch(r'lib/(arm64|arm)/([^/]+\.so)', n[len(folder):])
            if match:
                library(match[1], match[2], read(n))
        match = re.search(r'/(?:system|product|system_ext)/lib(64)?/([^/]+)$', '/' + n)
        if match and match[2] in JNI:
            library('arm64' if match[1] else 'arm', match[2], read(n))
        if re.search(r'/(?:system|product|system_ext)/etc/device_features/surya\.xml$', '/' + n):
            data = read(n)
            if not data.lstrip().startswith(b'<'):
                raise ValueError('Invalid device feature XML')
            add('system/etc/device_features/surya.xml', data)
    if not any('/lib/arm64/' in n for n in files):
        raise ValueError('No ARM64 camera libraries found; inspect the dump before packaging')

    files['module.prop'] = (
        f'id={MODULE}\n'
        'name=MIUI Camera for POCO X3 NFC (Surya)\n'
        f'version=v1.1.0-{digest[:7]}\n'
        'versionCode=110\n'
        'author=Surya\n'
        'description=Stock MIUI Camera app layer for Android 15 (LineageOS 22 / AOSP). '
        'Systemless, no ROM rebuild. Keeps the ROM camera HAL and SELinux enforcing.\n'
        'needRamdisk=false\n'
    ).encode()
    files['customize.sh'] = CUSTOMIZE.encode()
    files['system.prop'] = SYSTEM_PROP.encode()
    files['sepolicy.rule'] = SEPOLICY.encode()
    files['post-fs-data.sh'] = POST_FS_DATA.encode()
    files['service.sh'] = SERVICE.encode()
    files['uninstall.sh'] = UNINSTALL.encode()

    # Exclusive creation also protects the original dump if output is mistyped.
    with output.open('xb') as out:
        try:
            with ZipFile(out, 'w', ZIP_DEFLATED) as module:
                for path, data in sorted(files.items()):
                    module.writestr(path, data)
        except Exception:
            output.unlink()
            raise
    print(f'{output}: {len(files)} entries; source {source}; APK SHA256 {digest}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dump', type=Path, help='Surya dump directory or GitLab source ZIP')
    parser.add_argument('-o', '--output', type=Path, default=Path('Surya-MiuiCamera-KSU-test.zip'))
    args = parser.parse_args()
    root = args.dump
    if root.is_dir():
        names = [p.relative_to(root).as_posix() for p in root.rglob('*')
                 if not p.is_symlink() and p.is_file()]
        build(names, lambda n: (root / n).read_bytes(), args.output)
    else:
        with ZipFile(root) as archive:
            names = [n for n in archive.namelist() if not n.endswith('/')]
            if len(names) != len(set(names)):
                raise ValueError('Ambiguous duplicate paths in dump ZIP')
            build(names, archive.read, args.output)


if __name__ == '__main__':
    try:
        main()
    except (OSError, BadZipFile, KeyError, ValueError, RuntimeError) as error:
        sys.exit(f'Cannot package camera: {error}')

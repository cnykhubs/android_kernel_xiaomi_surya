#!/usr/bin/env python3
"""Build an experimental KernelSU Next module from a local Surya dump only."""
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
CUSTOMIZE = '''#!/system/bin/sh
[ "$KSU" = true ] || abort "Install with KernelSU Next"
[ "$(getprop ro.build.version.sdk)" = 35 ] || abort "Android 15 required"
[ "$(getprop ro.product.device)" = surya ] || abort "Only for surya"
pm list packages android 2>/dev/null | grep -qx 'package:android' || abort "Install in KernelSU Next after Android finishes booting"
case "$(pm path com.android.camera 2>/dev/null)" in
  ""|package:/system/app/SuryaMiuiCamera/*) ;;
  *) abort "Another com.android.camera is installed; refusing to shadow it" ;;
esac
set_perm_recursive "$MODPATH/system" 0 0 0755 0644
ui_print "Experimental: keep the LineageOS camera installed as a fallback"
ui_print "A working KernelSU system mount provider is required"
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
    files['module.prop'] = (f'id={MODULE}\nname=MIUI Camera for Surya (experimental)\n'
                            f'version=1-{digest[:10]}\nversionCode=1\nauthor=Surya\n'
                            'description=Stock camera app layer only, Android 15. Keeps the ROM camera HAL.\n').encode()
    files['customize.sh'] = CUSTOMIZE.encode()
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

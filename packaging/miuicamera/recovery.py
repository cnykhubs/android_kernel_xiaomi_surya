#!/usr/bin/env python3
"""Extract only camera inputs from the Surya Global MIUI 14 full recovery OTA."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile, BadZipFile

import brotli
import build

VERSION = 'V14.0.2.0.SJGMIXM'
ROM = f'miui_SURYAGlobal_{VERSION}_9aaad01ef3_12.0.zip'
URL = f'https://cdnorg.d.miui.com/{VERSION}/{ROM}'
MD5 = '9aaad01ef31ebf6817b2668ce5128fc8'
OUTPUT = f'Surya-MiuiCamera-{VERSION}-KSU-test.zip'
BLOCK = 4096
GIB = 1024 ** 3


def get_rom(path):
    checksum = hashlib.md5()
    if not path.exists():
        print('Downloading from Xiaomi to the runtime, not to the phone...', flush=True)
        partial = path.with_suffix('.part')
        with urlopen(URL, timeout=120) as response, partial.open('wb') as dst:
            if not response.geturl().startswith('https://'):
                raise ValueError('Refusing non-HTTPS download')
            for chunk in iter(lambda: response.read(2**20), b''):
                dst.write(chunk)
                checksum.update(chunk)
                if dst.tell() > 4 * GIB:
                    raise ValueError('Unexpected recovery ZIP size')
                if dst.tell() % (256 * 2**20) == 0:
                    print(dst.tell() // 2**20, 'MiB', flush=True)
        if checksum.hexdigest() != MD5:
            partial.unlink()
            raise ValueError('Wrong ROM checksum; check Xiaomi CDN availability')
        partial.replace(path)
    else:
        with path.open('rb') as src:
            for chunk in iter(lambda: src.read(2**20), b''):
                checksum.update(chunk)
        if checksum.hexdigest() != MD5:
            raise ValueError('Existing ROM does not match the pinned Global release')
    print('ROM MD5 verified:', MD5)


def parse_ranges(text):
    lines = text.splitlines()
    if len(lines) < 4 or lines[0] not in ('2', '3', '4'):
        raise ValueError('Unsupported transfer list version')
    for line in lines[4:]:
        if not line.strip():
            continue
        cmd, spec = line.split()
        if cmd not in ('new', 'zero', 'erase'):
            raise ValueError('Only full block OTAs are supported: ' + cmd)
        count, *numbers = map(int, spec.split(','))
        if count != len(numbers) or count % 2:
            raise ValueError('Malformed transfer ranges')
        for start, end in zip(numbers[::2], numbers[1::2]):
            if not 0 <= start < end <= 8 * GIB // BLOCK:
                raise ValueError('Invalid partition block range')
            if cmd == 'new':
                yield start * BLOCK, (end - start) * BLOCK


def reconstruct(ota, part, image):
    prefix = part + '.new.dat'
    compressed = prefix + '.br' in ota.namelist()
    decoder = brotli.Decompressor() if compressed else None
    ranges = parse_ranges(ota.read(part + '.transfer.list').decode('ascii'))
    # Stream the decompressed blocks directly to the sparse ext4 image.
    # zero and erase ranges are holes in a fresh full OTA image.
    left = 0
    with ota.open(prefix + ('.br' if compressed else '')) as data, image.open('xb') as out:
        for chunk in iter(lambda: data.read(65536), b''):
            buf = memoryview(decoder.process(chunk) if compressed else chunk)
            while buf:
                if not left:
                    offset, left = next(ranges, (0, 0))
                    if not left:
                        raise ValueError('Excess block data: ' + part)
                    out.seek(offset)
                n = min(len(buf), left)
                out.write(buf[:n])
                buf = buf[n:]
                left -= n
        if left or next(ranges, None) or (compressed and not decoder.is_finished()):
            raise ValueError('Incomplete partition: ' + part)


def extract_image(image, part, dest):
    # debugfs is read-only by default. Do not mount partitions or run OTA code.
    debugfs = shutil.which('debugfs') or '/usr/sbin/debugfs'
    def run(command):
        result = subprocess.run([debugfs, '-R', command, str(image)], cwd=dest,
                                capture_output=True, check=True, text=True, errors='replace')
        return result.stdout

    def entries(folder):
        for line in run('ls -p ' + folder).splitlines():
            fields = line.split('/')
            if len(fields) >= 7 and re.fullmatch(r'[A-Za-z0-9_+.-]+', fields[5]):
                if fields[5] not in ('.', '..'):
                    yield fields[5], fields[2]

    def copy(src, relative):
        target = dest / relative
        if target.exists():
            raise ValueError('Duplicate file: ' + relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        run(f'dump {src} {relative}')
        if not target.is_file() or not target.stat().st_size:
            raise ValueError('Could not read ' + src)

    roots = dict(entries('/'))
    if not roots:
        raise ValueError(f'{part}: unreadable filesystem; expected ext4')
    base = '/' + part if roots.get(part, '').startswith('04') else ''
    for sub in ('', 'etc', 'etc/device_features', 'lib64', 'lib', 'app', 'priv-app'):
        folder = base + '/' + sub
        for name, mode in entries(folder):
            rel = '/'.join(filter(None, [part, sub, name]))
            src = folder.rstrip('/') + '/' + name
            if mode.startswith('10') and (
                    (sub in ('', 'etc') and name == 'build.prop') or
                    (sub == 'etc/device_features' and name == 'surya.xml') or
                    (sub in ('lib', 'lib64') and name in build.JNI)):
                copy(src, rel)
            if (sub not in ('app', 'priv-app') or not mode.startswith('04') or
                    name.lower() not in ('camera', 'micamera', 'miuicamera')):
                continue
            for suffix in ('', '/lib/arm64', '/lib/arm'):
                for file, kind in entries(src + suffix):
                    if kind.startswith('10') and file.endswith('.so' if suffix else '.apk'):
                        copy(src + suffix + '/' + file, rel + suffix + '/' + file)
                        print('Extracted', rel + suffix + '/' + file)


def package(rom, output):
    with tempfile.TemporaryDirectory() as tmp, ZipFile(rom) as ota:
        root = Path(tmp) / 'dump'
        root.mkdir()
        parts = [p for p in ('system', 'product', 'system_ext', 'mi_ext', 'vendor')
                 if p + '.transfer.list' in ota.namelist()]
        if not parts:
            raise ValueError('Expected a full block OTA, not payload.bin or a fastboot package')
        for part in parts:
            print('Reading', part, flush=True)
            image = Path(tmp) / (part + '.img')
            reconstruct(ota, part, image)
            extract_image(image, part, root)
            image.unlink()
        names = [p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()]
        build.build(names, lambda n: (root / n).read_bytes(), output)
    with ZipFile(output) as module:
        if module.testzip():
            raise BadZipFile('Module verification failed')
    print('Module SHA256:', hashlib.sha256(output.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom', type=Path, default=Path(ROM))
    parser.add_argument('-o', '--output', type=Path, default=Path(OUTPUT))
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Choose another output filename or remove the old test ZIP')
    get_rom(args.rom)
    package(args.rom, args.output)


if __name__ == '__main__':
    main()

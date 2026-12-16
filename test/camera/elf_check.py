#!/usr/bin/env python3
"""Compare cameraserver ELFs without running any device code."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

STOCK = Path(__file__).resolve().parent.parent / 'cameraserver.zip'
STOCK_SHA = 'c981ef97bba5eec1574374c1cd968145a23b5f3653b2d453e755c779a280c0fd'


def inspect(path):
    def read(*opts):
        return subprocess.check_output(['readelf', '-W', *opts, str(path.resolve())],
                                       text=True, env=dict(os.environ, LC_ALL='C'))
    info = read('-h', '-l', '-d', '-n')
    for check in [r'Class:\s+ELF64', r'Machine:\s+AArch64', r'Type:\s+DYN',
                  r'Requesting program interpreter: /system/bin/linker64\]',
                  r'\(FLAGS_1\)[^\n]*\bPIE\b', r'GNU_RELRO', r'Android\s+0x00000004[^\n]*\s+description data: 23 00 00 00']:
        if not re.search(check, info, re.S):
            raise ValueError(f'{path.name}: missing ARM64/API 35 ELF property {check}')
    if re.search(r'\((?:RPATH|RUNPATH|TEXTREL)\)|GNU_STACK.*RWE', info):
        raise ValueError(f'{path.name}: unexpected dynamic path, text relocation or stack flags')
    imports = set()
    for line in read('--dyn-syms').splitlines():
        fields = line.split()
        if len(fields) >= 8 and fields[6] == 'UND':
            imports.add(' '.join((fields[3], fields[4], fields[7])))
    libs = re.findall(r'\(NEEDED\).*?\[(.*?)\]', info)
    build = re.search(r'Build ID: ([0-9a-f]+)', info)
    if not libs or not imports or not build:
        raise ValueError('Missing dependencies, dynamic imports or build ID')
    return {'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'build_id': build[1],
            'needed': libs, 'imports': sorted(imports)}


def compare(stock, candidate):
    if candidate['needed'] != stock['needed']:
        raise ValueError('DT_NEEDED libraries or load order differ from stock')
    added = set(candidate['imports']) - set(stock['imports'])
    if added:
        raise ValueError(f'{len(added)} new imports; review required: {sorted(added)[:5]}')


def validate_patched(stock, candidate, binary, baseline=None):
    compare(stock, candidate)
    if candidate['sha256'] == stock['sha256']:
        raise ValueError('Patched binary matches stock')
    if baseline is not None:
        compare(baseline, candidate)
        if baseline['sha256'] == candidate['sha256']:
            raise ValueError('Patch did not change the binary')
    if b'Rejecting unstable surya QCFA' not in binary:
        raise ValueError('RAW guard marker missing from patched executable')
    if b'Surya test: passing exact vendor-listed full-size JPEG without rounding' not in binary:
        raise ValueError('Experimental selfie JPEG marker missing from patched executable')


def reference():
    with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(STOCK) as archive:
        path = Path(temp) / 'cameraserver'
        path.write_bytes(archive.read('cameraserver'))
        if hashlib.sha256(path.read_bytes()).hexdigest() != STOCK_SHA:
            raise ValueError('Stock binary changed; review pins')
        info = inspect(path)
        maps = {Path(line).name for line in archive.read('cameraserver-libs.txt').decode().splitlines()}
        missing = set(info['needed']) - maps
        if missing:
            raise ValueError(f'Not mapped by device: {missing}')
        return info


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--patched', type=Path)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    stock = reference()
    records = {'stock': stock}
    for key, path in [('baseline', args.baseline), ('patched', args.patched)]:
        if path:
            records[key] = inspect(path)
            compare(stock, records[key])
    if args.patched:
        validate_patched(stock, records['patched'], args.patched.read_bytes(), records.get('baseline'))
    for key, record in records.items():
        print(f"{key}: {len(record['needed'])} direct libraries, {len(record['imports'])} imports")
    args.report.write_text(json.dumps(records, indent=2) + '\n')

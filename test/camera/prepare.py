#!/usr/bin/env python3
"""Pin the device build manifest and check vendor identity without loading blobs."""
import argparse
import hashlib
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = 'TheMuppets/proprietary_vendor_xiaomi_surya'
REV = '1278b9adebc628d86a4943654449959f75599416'
BLOBS = {
    'com.qti.chi.override.so': ('65b2f80e798c0c4ecd0d3a0bbe6e8a45',
                                '137fef8b5cdef504c99bfbb39c5c7b33ae0b76b78add45556790a5d3fb5ae906'),
    'camera.qcom.so': ('3af4a2320351e7391639213437f6e06d',
                       '6e3136205ece4eef821f32a7a23458d87d5756db2d1adf587a660489bdb02893'),
}


def manifest():
    data = (HERE.parent / 'build-manifest.xml').read_bytes()
    if hashlib.sha256(data).hexdigest() != '7ad06fd19542c3e2ae5a5ba53977b6e1d169968f61d8d486d97af8923afa9bbd':
        raise ValueError('Review the changed device manifest and vendor pins first')
    root = ET.fromstring(data)
    # A standalone XML has no parent manifest repository for relative URLs.
    root.find("remote[@name='github']").set('fetch', 'https://github.com/')
    root.remove(root.find("remote[@name='private']"))
    ET.SubElement(root, 'project', name=VENDOR, path='vendor/xiaomi/surya',
                  remote='github', revision=REV, upstream='refs/heads/lineage-22.2')
    projects = root.findall('project')
    for project in projects:
        if project.get('remote', 'github') not in ('github', 'aosp') or not re.fullmatch(
                '[0-9a-f]{40}', project.get('revision', '')):
            raise ValueError(project.attrib)
    return root


def verify_vendor(directory):
    for name, (expected_id, digest) in BLOBS.items():
        path = directory / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Unexpected contents: {name}')
        notes = subprocess.check_output(['readelf', '-n', path], text=True)
        if 'Build ID: ' + expected_id not in notes:
            raise ValueError(f'Build ID mismatch: {name}')
        print(f'{name}: matches crash Build ID {expected_id}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--vendor', type=Path, help='local vendor/lib64/hw directory')
    args = parser.parse_args()
    root = manifest()
    if args.vendor:
        verify_vendor(args.vendor)
    ET.ElementTree(root).write(args.output, encoding='utf-8', xml_declaration=True)
    print(f"{len(root.findall('project'))} pinned projects including candidate vendor tree")

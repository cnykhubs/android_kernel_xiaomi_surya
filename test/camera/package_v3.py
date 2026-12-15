#!/usr/bin/env python3
"""Package the checked v3 build; invoke only with the pinned Actions artifact."""
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = ('module.prop', 'guard.sh', 'mount-safety.sh', 'customize.sh', 'post-mount.sh')


def package(results):
    candidate = results / 'patched'
    data = candidate.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    # This checks identity against the downloaded build report as well as the
    # source/run pin enforced by the workflow; it is not a device runtime test.
    comparison = json.loads((results / 'comparison.json').read_text())
    if digest not in json.dumps(comparison):
        raise ValueError('Build report does not identify candidate')
    if b'Surya test: using bounded full-size JPEG buffer' not in data:
        raise ValueError('Buffer trial marker missing')
    subprocess.run([sys.executable, HERE / 'elf_check.py', '--patched', candidate,
                    '--report', results / 'comparison-verified.json'], check=True)
    output = results / 'Surya-Aperture-JPEG-Trial-v3-OneBoot.zip'
    with zipfile.ZipFile(output, 'x', zipfile.ZIP_DEFLATED) as archive:
        for name in NAMES:
            text = (HERE / 'oneboot-v2' / name).read_text().replace('@PAYLOAD_SHA256@', digest)
            if name == 'module.prop':
                text = text.replace('Temporary JPEG Test v2', 'Temporary JPEG Buffer Test v3')
                text = text.replace('version=2.0-test', 'version=3.0-test').replace('versionCode=2', 'versionCode=3')
            archive.writestr(name, text)
        archive.writestr('candidate', data)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() or hashlib.sha256(archive.read('candidate')).hexdigest() != digest:
            raise ValueError('Package integrity check failed')
        if set(archive.namelist()) != set(NAMES) | {'candidate'}:
            raise ValueError('Unexpected package contents')
    print('::notice::Candidate SHA256 ' + digest)
    print('::notice::Trial ZIP SHA256 ' + hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == '__main__':
    package(Path(sys.argv[1]))

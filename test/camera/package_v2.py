#!/usr/bin/env python3
"""Package one specific already-built experiment; this is not a runtime validation."""
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE_SHA = 'd4649d973d1d2acfc2210801f8b40cb8c8126fcdd33f65d6f00abb42b2e653cd'
NAMES = ('module.prop', 'guard.sh', 'mount-safety.sh', 'customize.sh', 'post-mount.sh')


def package(results):
    candidate = results / 'patched'
    data = candidate.read_bytes()
    if hashlib.sha256(data).hexdigest() != CANDIDATE_SHA:
        raise ValueError('Unexpected candidate; refusing to package')
    subprocess.run([sys.executable, HERE / 'elf_check.py', '--patched', candidate,
                    '--report', results / 'comparison-verified.json'], check=True)
    output = results / 'Surya-Aperture-JPEG-Trial-v2-OneBoot.zip'
    with zipfile.ZipFile(output, 'x', zipfile.ZIP_DEFLATED) as archive:
        for name in NAMES:
            text = (HERE / 'oneboot-v2' / name).read_text().replace('@PAYLOAD_SHA256@', CANDIDATE_SHA)
            archive.writestr(name, text)
        archive.writestr('candidate', data)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() or hashlib.sha256(archive.read('candidate')).hexdigest() != CANDIDATE_SHA:
            raise ValueError('Package integrity check failed')
        if set(archive.namelist()) != set(NAMES) | {'candidate'}:
            raise ValueError('Unexpected package contents')
    print('::notice::Trial ZIP SHA256 ' + hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == '__main__':
    package(Path(sys.argv[1]))

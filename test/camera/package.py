#!/usr/bin/env python3
"""Package only after comparing the unmodified and patched platform outputs."""
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

from elf_check import STOCK_SHA

HERE = Path(__file__).resolve().parent


def package(results):
    patched = results / 'patched'
    subprocess.run([sys.executable, HERE / 'elf_check.py', '--baseline', results / 'baseline',
                    '--patched', patched, '--report', results / 'comparison.json'], check=True)
    payload = patched.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    if digest == STOCK_SHA:
        raise ValueError('Refusing to package the unmodified phone binary')
    output = results / 'Surya-CameraService-OneBoot.zip'
    with zipfile.ZipFile(output, 'x', zipfile.ZIP_DEFLATED) as module:
        for name in ['module.prop', 'guard.sh', 'customize.sh', 'post-mount.sh']:
            script = (HERE / 'oneboot' / name).read_text().replace('@PAYLOAD_SHA256@', digest)
            module.writestr(name, script)
        module.writestr('candidate', payload)
    with zipfile.ZipFile(output) as module:
        if module.testzip() or hashlib.sha256(module.read('candidate')).hexdigest() != digest:
            raise ValueError('Module integrity check failed')
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == '__main__':
    package(Path(sys.argv[1]))

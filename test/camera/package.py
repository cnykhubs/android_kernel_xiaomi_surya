#!/usr/bin/env python3
"""Package only after comparing the patched output with the pinned stock ELF."""
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

from elf_check import STOCK_SHA

HERE = Path(__file__).resolve().parent
MODULE_FILES = ('module.prop', 'guard.sh', 'mount-safety.sh', 'customize.sh', 'post-mount.sh')
MODULE_SCRIPTS = HERE / 'oneboot-v2'


def module_scripts(payload_digest):
    """Render the audited tmpfs module; do not bind-exec directly from /data."""
    return {
        name: (MODULE_SCRIPTS / name).read_text().replace('@PAYLOAD_SHA256@', payload_digest)
        for name in MODULE_FILES
    }


def package(results):
    patched = results / 'patched'
    subprocess.run([sys.executable, HERE / 'elf_check.py', '--patched', patched,
                    '--report', results / 'comparison.json'], check=True)
    payload = patched.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    if digest == STOCK_SHA:
        raise ValueError('Refusing to package the unmodified phone binary')
    output = results / 'Surya-CameraService-OneBoot.zip'
    scripts = module_scripts(digest)
    with zipfile.ZipFile(output, 'x', zipfile.ZIP_DEFLATED) as module:
        for name, script in scripts.items():
            module.writestr(name, script)
        module.writestr('candidate', payload)
    with zipfile.ZipFile(output) as module:
        if module.testzip() or hashlib.sha256(module.read('candidate')).hexdigest() != digest:
            raise ValueError('Module integrity check failed')
        if set(module.namelist()) != set(MODULE_FILES) | {'candidate'}:
            raise ValueError('Unexpected module contents')
        if 'id=surya_camera_service_trial_v2' not in module.read('module.prop').decode():
            raise ValueError('Unsafe legacy module was packaged')
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == '__main__':
    package(Path(sys.argv[1]))

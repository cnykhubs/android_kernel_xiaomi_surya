#!/usr/bin/env python3
"""Run the pinned LineageOS rounding function and strict guard with host stubs."""
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path('services/camera/libcameraservice')
FILES = {
    'Android.bp': 'f0531656b23b694db62915cbca27d1c1e22d927096712d0d0845052b7e725bdc',
    'device3/Camera3Device.cpp': 'a130962cba742bf339a30f50708063efd83853a4cae4b5d2390a11be69fb53ad',
    'api2/CameraDeviceClient.cpp': '8d27bdd1751138f942c56cdcc1ae2306006d766566f637e70f9edd1f5dbbc416',
    'utils/SessionConfigurationUtils.cpp': '35b70622e5623cf1f2bb2796b15154771e5f549fca6faec5f1f0e7b1c35a78cd',
    'utils/SessionConfigurationUtils.h': 'afcf9edad640b60aceb00668af95c230d29cdf0723b492b803823e5ff53b9fb7',
}


def run(work, source, export=None):
    rev = ET.parse(HERE.parent / 'build-manifest.xml').find("project[@path='frameworks/av']").get('revision')
    if rev != 'c312a7accf37b3651974b6aac5a85a097705b82f':
        raise ValueError('Review the patch against the new manifest before continuing')
    for name, digest in FILES.items():
        path = BASE / name
        data = (source / path).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'Unexpected source revision: {name}')
        (work / path).parent.mkdir(parents=True, exist_ok=True)
        (work / path).write_bytes(data)
    subprocess.run(['git', 'apply', HERE / 'strict-jpeg.diff', HERE / 'guard-raw.diff'],
                   cwd=work, check=True)
    utils = work / BASE / 'utils'
    cpp = (utils / 'SessionConfigurationUtils.cpp').read_text()
    header = (utils / 'SessionConfigurationUtils.h').read_text()
    rounding = cpp[cpp.index('int64_t euclidDistSquare('):cpp.index('//check if format is 10-bit')]
    guard = cpp[cpp.index('    if (strictJpeg &&'):cpp.index('    if (!SessionConfigurationUtils::isDynamicRangeProfileSupported(dynamicRangeProfile,')]
    cap = re.search(r'constexpr int32_t ROUNDING_WIDTH_CAP = \d+;', header).group()
    # Only BLOB/JFIF are real inputs; other constants need distinct stub values.
    tags = sorted(set(re.findall(r'\b(?:ANDROID|HAL)_[A-Za-z0-9_]+', rounding + guard)))
    constants = ''.join(f'constexpr int {tag} = {33 if tag == "HAL_PIXEL_FORMAT_BLOB" else i + 100};\n'
                        for i, tag in enumerate(tags))
    code = (HERE / 'host.cpp.in').read_text().replace('@CONSTANTS@', constants + cap)
    (work / 'host.cpp').write_text(code.replace('@ROUNDING@', rounding).replace('@GUARD@', guard))
    subprocess.run(['g++', '-std=c++17', '-fsanitize=undefined', '-fno-sanitize-recover=all',
                    'host.cpp', '-o', 'test-rounding'], cwd=work, check=True)
    subprocess.run([work / 'test-rounding'], check=True)

    device = work / BASE / 'device3'
    camera = (device / 'Camera3Device.cpp').read_text()
    start = camera.index('    // CamX on surya')
    end = camera.index('    // Do the HAL configuration;', start)
    assert end < camera.index('mInterface->configureStreams(')
    assert '"device3/SuryaStreamGuard.cpp"' in (work / BASE / 'Android.bp').read_text()
    code = (HERE / 'streams.cpp.in').read_text().replace('@CALLSITE@', camera[start:end])
    (device / 'streams.cpp').write_text(code)
    subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-fsanitize=undefined',
                    '-fno-sanitize-recover=all', 'streams.cpp', 'SuryaStreamGuard.cpp',
                    '-o', 'test-streams'], cwd=device, check=True)
    subprocess.run([device / 'test-streams'], check=True)
    if export:
        export.mkdir(parents=True, exist_ok=False)
        for name in ('SuryaStreamGuard.cpp', 'SuryaStreamGuard.h'):
            shutil.copyfile(device / name, export / name)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        run(Path(directory), Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) == 3 else None)

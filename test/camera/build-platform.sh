#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Use a disposable, populated LineageOS tree. Never install anything on a device.
set -eo pipefail
probe=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:?Android source tree required}" && pwd)
results=$(realpath -m "${2:?New output directory required}")
cd "$root"
test -f build/envsetup.sh && test -f vendor/xiaomi/surya/surya-vendor.mk || {
    echo 'Missing LineageOS or Surya vendor tree' >&2; exit 1;
}
mkdir "$results"
python3 "$probe/prepare.py" "$results/manifest.xml" --vendor vendor/xiaomi/surya/proprietary/vendor/lib64/hw
python3 - "$results/manifest.xml" <<'PY'
import subprocess, sys, xml.etree.ElementTree as ET
pins = {p.get('path', p.get('name')): p.get('revision') for p in ET.parse(sys.argv[1]).findall('project')}
for path in ('build/make', 'build/soong', 'frameworks/av', 'frameworks/native', 'frameworks/base',
             'system/core', 'system/media', 'hardware/interfaces', 'bionic', 'vendor/lineage',
             'device/xiaomi/surya', 'vendor/xiaomi/surya', 'prebuilts/clang/host/linux-x86'):
    if subprocess.check_output(['git', '-C', path, 'rev-parse', 'HEAD'], text=True).strip() != pins[path]:
        sys.exit(f'Wrong revision: {path}')
PY
av="$root/frameworks/av"
test -z "$(git -C "$av" status --porcelain)" || { echo 'Dirty frameworks/av'; exit 1; }
python3 "$probe/verify.py" "$av"
SURYA_AV_SOURCE="$av" python3 -m unittest discover -s "$probe" -p 'test_experimental_jpeg.py' -v
SURYA_AV_SOURCE="$av" python3 -m unittest discover -s "$probe" -p 'test_jpeg_buffer.py' -v
# Do not apply experimental-jpeg-buffer.diff: keep the HAL-reported JPEG clamp
# unchanged for this two-output-stream route candidate.
patches=("$probe/experimental-surya-jpeg.diff" "$probe/experimental-surya-selfie-jpeg.diff" "$probe/guard-raw.diff")
applied=()
restore() {
    local i
    for ((i=${#applied[@]}-1; i>=0; i--)); do
        git -C "$av" apply --reverse "${applied[i]}" || {
            echo 'Patch revert failed; discard this tree' >&2
            return 1
        }
    done
}
trap restore EXIT
for patch in "${patches[@]}"; do
    git -C "$av" apply --check "$patch"
    git -C "$av" apply "$patch"
    applied+=("$patch")
done
# Android shell setup is not compatible with nounset.
source build/envsetup.sh
lunch lineage_surya-bp1a-user
test "$(get_build_var TARGET_DEVICE)" = surya
test "$(get_build_var TARGET_ARCH)" = arm64
test "$(get_build_var TARGET_BUILD_VARIANT)" = user
binary="${ANDROID_PRODUCT_OUT:?}/system/bin/cameraserver"
echo 'Building patched cameraserver only'
m -j"${JOBS:-4}" cameraserver
cp "$binary" "$results/patched"
python3 "$probe/elf_check.py" --patched "$results/patched" --report "$results/comparison.json"
echo 'Static checks passed. This is NOT an installation or a runtime ABI test.'

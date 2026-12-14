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
patches=("$probe/strict-jpeg.diff" "$probe/guard-raw.diff")
git -C "$av" apply --check "${patches[@]}"
# Android shell setup is not compatible with nounset.
source build/envsetup.sh
lunch lineage_surya-bp1a-user
test "$(get_build_var TARGET_DEVICE)" = surya
test "$(get_build_var TARGET_ARCH)" = arm64
test "$(get_build_var TARGET_BUILD_VARIANT)" = user
binary="${ANDROID_PRODUCT_OUT:?}/system/bin/cameraserver"
echo 'Building unmodified cameraserver'
m -j"${JOBS:-4}" cameraserver
cp "$binary" "$results/baseline"
python3 "$probe/elf_check.py" --baseline "$results/baseline" --report "$results/baseline.json"
restore() {
    git -C "$av" apply --reverse "${patches[@]}" || { echo 'Patch revert failed; discard this tree'; exit 1; }
}
git -C "$av" apply "${patches[@]}"
trap restore EXIT
echo 'Building patched cameraserver'
m -j"${JOBS:-4}" cameraserver
cp "$binary" "$results/patched"
python3 "$probe/elf_check.py" --baseline "$results/baseline" --patched "$results/patched" \
    --report "$results/comparison.json"
echo 'Static checks passed. This is NOT an installation or a runtime ABI test.'

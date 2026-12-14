#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run only inside the fresh CI repo client, before lunch.
set -euo pipefail
scripts="$GITHUB_WORKSPACE/test/camera"
reports="$GITHUB_WORKSPACE/reports"
python3 "$scripts/minimal.py" "$reports/projects.txt" > "$reports/native-projects.txt"
mapfile -t paths < <(grep -vxE 'frameworks/av|prebuilts/clang/host/linux-x86|prebuilts/rust' "$reports/native-projects.txt")
# Avoid syncing every historical toolchain, especially Windows and macOS binaries.
sparse_toolchain() {
    local path=$1 rev=$2 folder=$3
    git init -q "$path"
    git -C "$path" remote add origin "https://android.googlesource.com/platform/$path"
    git -C "$path" fetch -q --depth=1 --filter=blob:none origin "$rev"
    git -C "$path" sparse-checkout init --cone
    git -C "$path" sparse-checkout set "$folder"
    git -C "$path" checkout -q --detach "$rev"
    test -d "$path/$folder/bin"
}
echo "::notice::Sync ${#paths[@]} platform projects plus AV and two sparse toolchains"
repo sync -c --no-tags --no-clone-bundle --fail-fast -j6 --retry-fetches=2 "${paths[@]}"
sparse_toolchain prebuilts/clang/host/linux-x86 96266255abde668f1bf100bf2c47363b96b7a21e clang-r536225
sparse_toolchain prebuilts/rust b40554a23088fb75aa6945dfe8e65169c8484da3 linux-x86/1.81.0
df -h .

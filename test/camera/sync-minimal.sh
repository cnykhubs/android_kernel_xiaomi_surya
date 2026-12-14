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
    # Android.bp uses module types registered by Go plugins outside the
    # versioned binary folders. Include their complete source directories.
    local -a plugins
    mapfile -t plugins < <(git -C "$path" ls-tree -r --name-only "$rev" |
        sed -n 's|/[^/]*\.go$||p' | sort -u)
    if [[ $path == prebuilts/clang/host/linux-x86 ]]; then
        # The platform libclang module points here, not into ClangDefaultVersion.
        plugins+=(clang-stable)
    fi
    git -C "$path" sparse-checkout set "$folder" "${plugins[@]}"
    git -C "$path" checkout -q --detach "$rev"
    test -d "$path/$folder/bin"
    if [[ $path == prebuilts/clang/host/linux-x86 ]]; then
        test -f "$path/clang-stable/lib/libclang.so"
    fi
}
echo "::notice::Sync ${#paths[@]} platform projects plus AV and two sparse toolchains"
sparse_toolchain prebuilts/clang/host/linux-x86 96266255abde668f1bf100bf2c47363b96b7a21e clang-r536225 &
clang_pid=$!
sparse_toolchain prebuilts/rust b40554a23088fb75aa6945dfe8e65169c8484da3 linux-x86/1.81.0 &
rust_pid=$!
repo sync -c --no-tags --no-clone-bundle --fail-fast -j10 --retry-fetches=2 "${paths[@]}"
wait "$clang_pid"
wait "$rust_pid"
df -h .

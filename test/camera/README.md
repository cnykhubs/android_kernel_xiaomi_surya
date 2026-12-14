# Surya CameraService: full-array JPEG and RAW session experiments

This is a development kit, **not** a flashable module or a resolution unlock. It
applies to `frameworks/av` at the revision in `../build-manifest.xml`. It does
not patch the uploaded executable, change the kernel, or add camera privileges.

For nonprivileged `id.surya.aperture` and its dotted test package variants on
`surya`, reject a JFIF/BLOB createStream request if the original size equals
`ANDROID_SENSOR_INFO_PIXEL_ARRAY_SIZE` and CameraService substituted another
size. Keep the standard rounding cap, exact matches, session/permission checks,
and buffer limits. Only the normal createStream path opts in. A vendor-only
size is not a standard Camera2 stream. T3 only probes these sizes and won't
exercise this guard; T2 requests the actual stream and can fall back on failure.

## RAW session guard

`guard-raw.diff` compiles `SuryaStreamGuard.cpp` into `libcameraservice` and
checks the assembled output pair before `Camera3Device` enters the HAL. The
observed failure was CHI use-case initialization returning -38 followed by
SIGSEGV in `chi_override_flush` during teardown. T4 requests RAW16 9248x6944
and a 1600x1200 PRIVATE preview. The guard rejects just that pair, in either
order, via the existing cancel/`BAD_VALUE` path. It targets nonprivileged
normal-mode clients on surya camera 0, vendor incremental `df90a68016`, two
streams, no input. It does not change flush or grant access to any client.
This is containment, not a fix for the proprietary CHI implementation. Other
combinations are unverified; keep the QCFA override disabled.

CI cross-compiles only the stream matcher as `libsurya_camera_guard.a` for
ARM64 Android API 35. This archive is for developers, **not** a replacement
for `libcameraservice`, a vendor `.so`, `cameraserver`, or a KernelSU module.
Soong compiles the matcher from source, not from this archive.

## Host regression

Run `python3 test/camera/verify.py /path/to/frameworks/av` in this repository.
The test verifies five input SHA-256s and applies both patches in a temporary
copy. It compiles the original distance and rounding functions and the added
rejection block with stub metadata and binder responses. A second harness runs the new Camera3Device block with mock streams and
checks cancellation and HAL calls. Neither test builds the platform or runs a HAL. Cases include
unlisted sensor sizes, missing pixel metadata, ordinary requests and simulated
full-size JPEG entries for both lenses.

## Component build (requires a separate prepared Android source tree)

Use a disposable, clean LineageOS 22.2 checkout matching the manifest, including
`vendor/xiaomi/surya/surya-vendor.mk` and matching vendor inputs. The public
build manifest omits proprietary projects. Do not run this in the kernel tree.
From the Android root, after setting `PROBE` to the absolute path of this folder:

```bash
set -e
test -f vendor/xiaomi/surya/surya-vendor.mk
python3 "$PROBE/verify.py" "$PWD/frameworks/av"
source build/envsetup.sh
breakfast surya userdebug
test "$(get_build_var TARGET_DEVICE)" = surya
test "$(get_build_var TARGET_ARCH)" = arm64
m cameraserver
cp "$ANDROID_PRODUCT_OUT/system/bin/cameraserver" "$ANDROID_PRODUCT_OUT/cameraserver.baseline"
git -C frameworks/av apply --check "$PROBE/strict-jpeg.diff" "$PROBE/guard-raw.diff"
git -C frameworks/av apply "$PROBE/strict-jpeg.diff" "$PROBE/guard-raw.diff"
m cameraserver
readelf -h -n -d "$ANDROID_PRODUCT_OUT/system/bin/cameraserver"
```

Keep baseline and patched outputs off-device until both have been compared to
the original ELF and runtime dependency list. Matching SONAMEs alone cannot
prove ABI compatibility. A complete build needs the platform source tree even
when the requested target is only `cameraserver`.

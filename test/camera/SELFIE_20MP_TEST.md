# Front selfie 20 MP: isolated CameraService test candidate

## Evidence basis

Use the v3-active `dumpsys media.camera` audit in
[`SELFIE_20MP_DUMPSYS_AUDIT.md`](SELFIE_20MP_DUMPSYS_AUDIT.md). Camera 1's
standard Android stream list exposes JPEG only through 2592 x 1940, but the
Xiaomi `availableStreamConfigurations` and
`availableLimitStreamConfigurations` both list the vendor BLOB entry
5184 x 3880. The r2 device run confirms the exact vendor stream can be configured when
CameraService rounding is narrowly bypassed. That run then exposed a separate
CameraService JPEG-buffer clamp, which is the target of the follow-up trial.

## Candidate source files

- `aperture-handoff.diff` adds a camera-1-only `5184x3880` selection to the
  isolated test app (versionCode 9 / `1.4-test-selfie20mp-r2`). It does not
  broaden the normal camera size list.
- The r2 device log confirmed camera 1 configured the exact 5184x3880 JPEG
  stream with preview omitted, and Camera2 reported capture-start and
  capture-completed, but no JPEG reached ImageReader. CameraService explicitly
  logged that its calculated JPEG buffer exceeded the camera's 15,085,448-byte
  `android.jpeg.maxSize` and was clamped. The follow-up buffer trial therefore
  extends the existing exact-device/package gate to camera 1 and permits only
  the exact 5184x3880 request with the observed 2592x1940 / 15,085,448-byte
  metadata tuple and a 64 MiB hard ceiling. This is still experimental and
  requires a new on-device capture to validate.
- `experimental-surya-selfie-jpeg.diff` is an incremental patch applied after
  the original v3 `experimental-surya-jpeg.diff`. Together they bypass rounding
  only for nonprivileged `id.surya.aperture.test2`, logical (non-physical)
  camera, exact Surya device and vendor build `df90a68016`, JPEG/BLOB + JFIF,
  and the exact vendor sizes: rear ID 0 at 9248 x 6944 (existing v3 behavior),
  or front ID 1 at 5184 x 3880 (new test). Other clients, cameras, sizes, RAW,
  and formats continue through normal rounding.
- `experimental-jpeg-buffer.diff` now allows the front 5184x3880 request to
  exceed `android.jpeg.maxSize` only for that same nonprivileged test client,
  only with observed standard JPEG metadata 2592x1940 / 15,085,448 bytes, and
  only if the calculated buffer is at most 64 MiB. The rear trial remains
  separately pinned to its previously observed metadata and 192 MiB ceiling.
- `test_selfie_20mp_candidate.py` checks patch applicability against the pinned
  CameraService source when `SURYA_AV_SOURCE` is supplied, compiles the exact
  client and stream predicates as a host test, and checks the app test option.

This does not modify camera HAL metadata, fake a standard capability, or add a
20 MP mode to every app. The existing CameraService full-size trial in the v3
module is camera-0-only; this is a separate camera-1-scoped experiment.

## Validation and safety limits

Host checks are not a CameraService build or device capture. The CI workflow
produces a test-only, one-boot KernelSU ZIP only after building the pinned
CameraService, comparing its ELF against stock, and checking the embedded
payload. The ZIP is tightly gated to the matching Surya ROM, stock cameraserver
and camera override file, enforcing SELinux, early KernelSU, and no armed QCFA
module; it is a rollback-oriented experiment, not a supported fix. The app
selection change remains `aperture-handoff.diff`; it is source patch material,
not an APK.

Before any device test, disable v3 and reboot to the stock camera server; do
not replace v3 in place, combine modules, or install a persistent kernel. Keep
a reliable safe-mode/rollback route. Capture one front JPEG and record all of
the following: requested ImageReader size, CameraService's configured stream
size, HAL configure/capture result, buffer dimensions, JPEG SOF dimensions,
provider/camera-service liveness, and logs through clean camera close. A
successful vendor metadata entry alone is not a successful capture. Stop
immediately on provider death, camera ID loss, or failed rollback. Do not claim
the mode is fixed unless the saved JPEG is actually 5184 x 3880 and repeated
capture/close cycles are stable.

## Stock comparison

No extra stock log is needed to identify the vendor-vs-standard metadata
mismatch or to prepare this narrowly gated candidate. To claim the same vendor
entry and behavior are present with v3 disabled, the missing comparison is a
stock-boot camera-1 `dumpsys media.camera` with the same characteristic fields
plus a controlled 5184 x 3880 capture's configured stream and actual JPEG
result. `SELFIE_20MP_DUMPSYS_AUDIT.md` lists these exact fields; do not send an
unfiltered logcat in place of them.

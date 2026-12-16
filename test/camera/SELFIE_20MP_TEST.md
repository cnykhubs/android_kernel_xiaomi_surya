# Front selfie 20 MP: investigation status

> **WITHDRAWN — not a fix and not for another device trial.** The user reports
> three front 20 MP attempts froze. In particular, enlarging CameraService's
> BLOB allocation beyond the HAL-reported `android.jpeg.maxSize` did not solve
> the failure. The front 64 MiB buffer exception has been removed from the
> patch; do not restore it or package it as a candidate. There is no verified
> device fix at this point.

## Evidence basis

Use the v3-active `dumpsys media.camera` audit in
[`SELFIE_20MP_DUMPSYS_AUDIT.md`](SELFIE_20MP_DUMPSYS_AUDIT.md). Camera 1's
standard Android stream list exposes JPEG only through 2592 x 1940, but the
Xiaomi `availableStreamConfigurations` and
`availableLimitStreamConfigurations` both list the vendor BLOB entry
5184 x 3880. The r2 device run confirms the exact vendor stream can be configured when
CameraService rounding is narrowly bypassed. It then exposed a JPEG-buffer
clamp, but the subsequent buffer enlargement failed in three user-reported
attempts; the clamp is a correlation, not an established root cause.

## Historical experimental source files (not a candidate)

- `aperture-handoff.diff` adds a camera-1-only `5184x3880` selection to the
  isolated test app (versionCode 9 / `1.4-test-selfie20mp-r2`). It does not
  broaden the normal camera size list.
- The r2 device log confirmed camera 1 configured the exact 5184x3880 JPEG
  stream with preview omitted. Camera2 logged capture-start at 19:21:29.309
  and capture-completed at 19:21:29.399, but no ImageReader callback appears
  before Camera3 begins disconnecting at 19:21:35.622. In this app,
  `capture_completed` is logged from `onCaptureCompleted`; JPEG delivery is
  logged separately by the ImageReader listener. The app schedules a 12-second
  timeout, but `close()` removes it, and the trace shows no timeout event. The
  cause of the early disconnect is unknown, so the log proves no JPEG callback
  during the recorded open interval, not a full 12-second no-image timeout.
  CameraService logged a
  calculated JPEG buffer above the HAL-reported 15,085,448-byte
  `android.jpeg.maxSize`, then clamped it. The host-side proportional formula
  yields about 59.6 MB for this tuple. A later 64 MiB exception was tried by the
  user and resulted in three reported freezes; it therefore did not establish
  the clamp as the root cause and was removed from the front-camera patch. The
  original r2 trace has no buffer-error or provider-crash detail that localizes
  the missing output.
- `experimental-surya-selfie-jpeg.diff` is an incremental patch applied after
  the original v3 `experimental-surya-jpeg.diff`. Together they bypass rounding
  only for nonprivileged `id.surya.aperture.test2`, logical (non-physical)
  camera, exact Surya device and vendor build `df90a68016`, JPEG/BLOB + JFIF,
  and the exact vendor sizes: rear ID 0 at 9248 x 6944 (existing v3 behavior),
  or front ID 1 at 5184 x 3880 (new test). Other clients, cameras, sizes, RAW,
  and formats continue through normal rounding.
- `experimental-jpeg-buffer.diff` retains only the earlier, separately scoped
  rear-camera buffer experiment. For camera 1, the host regression now asserts
  the original HAL-reported `android.jpeg.maxSize` clamp remains in place; this
  is a guard against accidentally reintroducing the failed front exception.
- `test_selfie_20mp_candidate.py` checks patch applicability against the pinned
  CameraService source when `SURYA_AV_SOURCE` is supplied, compiles the exact
  client and stream predicates as a host test, and checks the app test option.

These historical patches did not modify camera HAL metadata or fake a standard
capability. The r2 front-camera path is withdrawn; its one-output-stream session
configured 5184x3880, but returned no ImageReader callback. Do not treat vendor
stream metadata or successful stream configuration as proof of a working 20 MP
capture.

## New route candidate: front JPEG plus active preview (v10)

The next candidate changes the session shape, not the JPEG buffer: configure
both the preview Surface and the exact vendor-listed 5184x3880 BLOB/JFIF
ImageReader, keep the preview repeating, and target only the JPEG surface for
the still request. The r2 attempt configured only the ImageReader. Public CHI
source copies suggest a two-stream predicate can select a QCFA full-size path,
but the matching predicate in the pinned binary and the front sensor's runtime
mode remain unverified. This is a targeted route hypothesis, not a diagnosed
fix. The front buffer stays at the original HAL-reported `android.jpeg.maxSize`
clamp; no buffer exception is part of this candidate.

A fresh, exact-revision CameraService one-boot module and matching v10 test APK
must be built together before this route candidate is available. Earlier
cameraservice/kernel ZIPs and the r2 APK are not interchangeable with it.
Build/package success would establish artifact integrity only, not that the
front JPEG path returns an image or repairs the reported freeze.

## Validation status and next engineering evidence

The prior host tests only validated source predicates. CI successfully built
and package-checked the experimental camera-server payload, but that is not a
CameraService runtime test. The generated test artifacts were deleted from the
Actions runs after the freezes were reported. None of those results validates
a front 20 MP capture, and the withdrawn 64 MiB exception must not be rebuilt,
flashed, or proposed again.

The supplied r2 trace records stream configuration and capture metadata
completion but does not include a JPEG delivery callback, a Camera3 buffer
error, a HAL/CHI failure detail, or a provider crash. The later freeze reports
have no accompanying diagnostic traces in the workspace, so the failure stage
cannot be localized from current evidence. The separately built CRM queue-lock
AnyKernel package is not a selfie-camera candidate: the available front 20 MP
trace contains no CRM queue-race diagnostic linking that kernel change to the
missing JPEG. Do not flash it as a fix for this issue. Static inspection of the pinned HAL and CHI binaries has now mapped CamX's JPEG-buffer negotiation and JPEG-encode failure messages to named local functions in the HAL's embedded mini-symbol table; details are in [`SELFIE_20MP_VENDOR_BLOB_AUDIT.md`](SELFIE_20MP_VENDOR_BLOB_AUDIT.md). A CHI source-mirror cross-check suggests a QCFA selector may require exactly two configured streams, while r2 configured only the JPEG ImageReader. The exact selector path in the pinned binary and runtime usecase remain unconfirmed. Serialized front mode values (`capability=0`, `RemosaicTypeInfo=4`) cannot be mapped safely to CamX enums here; the rear IMX682 9248x6944 mode has the same pair, so these numbers do not prove QCFA inclusion or exclusion. The active-preview candidate therefore tests a route hypothesis only, not a diagnosis.

A root-cause fix now requires diagnostic evidence from an already-recorded
failed attempt or independently available traces: Camera3's result/error
notifications and output-buffer status for the frame, vendor CHI/CamX logs
covering that frame, and cameraserver/provider liveness around the freeze. Do
not repeat the selfie trial to collect these. If those existing records cannot
be recovered, the next responsible step is vendor implementation/source access
or an independently instrumented reproduction—not another guessed buffer
change. Keep the standard JPEG path and the reported max-size clamp intact
until a cause and safe remedy are demonstrated.

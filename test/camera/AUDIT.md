# CameraService build audit

Historical audit: after this audit, the user requested a single patched build.
The pipeline compares the candidate directly with stock; the baseline-specific
recommendation below describes the earlier, more conservative plan.

Status: **no validated flashable module or working 64 MP fix has been produced.** Run `49433443736` reached an ELF check after compilation but failed on an additional dynamic import; its log annotations do not establish whether that ELF was baseline or patched. Do not use the earlier QCFA probe for RAW capture.

## 64 MP investigation on the existing LineageOS device

- The camera-0 static dump advertises 9248 x 6944 JPEG (format 33) and YUV (format 35) in the Qualcomm QCFA and Xiaomi vendor stream tables, while the standard stream configuration table starts at 4624 x 3472. The Xiaomi table also lists full-size RAW formats. These are metadata claims, not evidence that any particular stream combination can be configured or captured successfully.
- The failing RAW trial reached CHI with operation mode `0x0`, then `CreateUsecaseObject` failed and the provider crashed during cleanup. The cause of the configuration failure is not established. Do not retry the unsafe combination or assume that merely advertising the vendor sizes to Camera2 fixes capture.
- Static inspection of the supplied Mi Camera APK found that its Pixel module disables parallel sessions when Ultra Pixel RAW is enabled, and selects rear nonparallel mode `0x80f3`; its parallel HD path uses `0x9004`. In the same APK, `MiCamera2Shot.isInQcfaMode` includes `0x80f3` among several modes, subject to QCFA capability. Its `startPreviewSessionImpl` conditionally adds a photo ImageReader to the session; the ImageReader uses configured photo dimensions and format. The APK's `MiCamera2ShotStill.generateRequestBuilder` conditionally adds the photo reader surface; when the preview is requested, the QCFA-mode branch skips adding the preview target except for the identified front-bokeh camera. The session can still configure a preview surface: configured outputs and the targets in an individual capture request are different. These facts alone do not identify which dimensions, format, other surfaces or request tags are used for a specific capture, or prove operation on this LineageOS device. Do not substitute either constant without tracing and testing the complete path.
- In a public Qualcomm reference tree (not verified as the source of the installed blob), `chi-cdk/core/chiusecase/chxusecaseutils.cpp` at `comprehensive9/vendor_qcom_proprietary` commit `36fc163a534963a5b3af52186af5efcc63401ad2` selects a Quad CFA usecase for certain two-stream configurations with a full-size JPEG/YUV/HEIF snapshot; that selector does not classify RAW as the snapshot in the Quad CFA matching branch. The Surya CHI blob contains `QuadCFAMatchingUsecase` and `Quad CFA usecase selected` strings, but string matches do not prove identical code or behavior. This helps explain why the failed RAW trial is not a valid test of a JPEG/YUV remosaic path; it does not establish a safe configuration, operation mode, or working capture.
- The device property dump lists `com.android.camera` in `persist.vendor.camera.privapp.list`, and the supplied Mi Camera APK uses that package name. In the pinned CameraService source, this list controls `mPrivilegedClient`; for a privileged client, the stream-dimension rounding function bypasses rounding for BLOB and YUV. This is a static match, not proof that the APK installs, has the necessary permissions, or produces 64 MP. The captured logs also report the package missing at an earlier time; that does not establish its present installation state. Do not add arbitrary apps to the property as a workaround: it changes more than the desired 64 MP path.
- The previous baseline-and-patch workflow run `49433443736` failed closed because an ELF had a new `android::base::StartsWith` import relative to the pinned stock executable. This is a compatibility warning, not proof of an actual runtime failure or a reason to waive the check. The requested future single-patch build remains a separate guard experiment, not a 64 MP fix.

## Observations

- Run `49241601680` failed after its hosted runner lost communication. GitHub does not identify a definitive cause. Near failure, swap reached 17,407/17,407 MiB and available RAM was about 1.1 GiB. The `soong_build` process reached approximately 12,459,000 KiB resident. Severe memory pressure is strongly supported; a specific OOM kill is not proven. About 24 GiB disk remained.
- The reduced selection still includes 634 of 1,145 projects, including 248 under external and 109 under hardware. Soong loads a whole build graph, not just the requested binary; reducing Ninja jobs alone does not necessarily reduce that graph's live memory. `GOMEMLIMIT=10GiB` and `GOGC=50` did not prevent memory exhaustion in this run. The Go memory limit is soft, and process RSS and swapped memory are not equivalent to its controlled heap.
- Source `camera/cameraserver/Android.bp` at pinned frameworks/av revision `c312a7accf37b3651974b6aac5a85a097705b82f` lists `libcameraservice` under `static_libs`. The stock executable has no `DT_NEEDED` for libcameraservice. Building and checking the executable is therefore the right target for these CameraService changes; the marker check still must be passed by a real build.
- The stock and candidate comparison checks architecture, interpreter, API note, PIE, dynamic imports, and exact ordered direct dependencies. This is conservative: source/build configuration differences may reject an otherwise usable candidate. It does not verify transitive ABI behavior, matching all device libraries, runtime behavior, or vendor HAL stability.
- `ALLOW_MISSING_DEPENDENCIES=true` is restricted to the reduced checkout; a missing dependency on the actual build path must fail the Ninja build. A green host test or successful partial graph is not a successful device build.
- The vendor project revision is a candidate, not a proven exact nightly source tree. Matching two camera HAL build IDs and comparing direct imports does not establish complete ROM or vendor equivalence.
- One-boot checks are fail-closed around the exact ROM, stock executable hash, config hash, SELinux enforcing, early KernelSU, and payload hash; the module disables itself before mounting. Host simulations are not a device boot or proof of rollback in all failure modes. Do not combine with other camera modules. The guard contains one observed bad RAW/preview combination, not a CHI repair or 64 MP unlock.

## Tests run during audit

- Pinned source harness: 12 JPEG cases and 16 mocked session cases passed.
- Python unittest discovery: 8 tests passed, including 17 one-boot simulated cases and rejection of invalid ELFs.
- Source/ELF static linking checked from pinned Android.bp and the stock executable's dynamic section.

## Before another expensive build

1. Do not rerun the same small-runner graph unchanged. Either use a runner with materially more RAM and sufficient disk, or reduce Soong's scanned graph in controlled, pinned increments.
2. Any graph reduction must retain required build plugins, product configuration and dependency checks. Record which paths were excluded; do not silently stub missing inputs or weaken ELF/packaging validation. Failure to resolve graph dependencies means stop, not ship.
3. Confirm a clean baseline executable, then build and compare the patch. Verify marker, dependency order and imports, package integrity, and exact artifact before calling anything flashable. Static success still requires a separate risk assessment and controlled device validation.

## Targeted Aperture JPEG work in progress

`experimental-surya-jpeg.diff` is a **failed, withdrawn experiment** for
`id.surya.aperture.test2` only. It preserves a 9248 x 6944 BLOB/JFIF surface
for camera 0 on the identified Surya vendor revision instead of rounding that
one request. It does not change RAW, select a vendor operation mode, give the
client privileged status, or guarantee HAL acceptance. The exact dimensions
come from the supplied camera-0 vendor metadata; the code currently gates on
the vendor revision, not a runtime check of that metadata. A fake package with
the same name cannot coexist with the test APK, but package-name gating is not
an APK signature check. The JPEG buffer is still subject to the nonprivileged
CameraService maximum-buffer clamp. Build-only inspection is allowed, but do not package or flash until these
limitations and provider-crash risks are addressed.

Host-only predicate checks: `SURYA_AV_SOURCE=/path/to/pinned/frameworks/av
python3 -m unittest discover -s test/camera -p test_experimental_jpeg.py -v`.
A passing host test is neither an Android build nor a camera capture test.

Build `49463287069` successfully compiled the patched cameraserver once and
passed the pinned stock import/dependency comparison. Its candidate SHA-256 is
`d4649d973d1d2acfc2210801f8b40cb8c8126fcdd33f65d6f00abb42b2e653cd`.
Packaging run `49474430892` rechecked that exact artifact and produced a
one-boot experimental module plus the previously signed T2 APK. APK SHA-256:
`4dfe02de2248860fe3a0a5f8b5a502cf3e0a189cac8d00b75e69001cb5eeb35b`.
The package and host checks are not a boot or runtime test. The vendor JPEG
configuration may fail or crash the camera provider; boot or rollback behavior
cannot be guaranteed on a real device. The module is not a validated fix and
must never be combined with the previous QCFA RAW test.

## Device test: stop and do not retry

The user reported that after the one-boot experiment both the isolated T2
application and stock `org.lineageos.aperture` exited. The supplied crash
log reports `CameraUnavailableException` with **Available cameras: 0** for
both applications. The log does not contain enough evidence to determine why
the camera service or provider exposed zero devices. The user subsequently
reported the module status: `One-boot overlay mounted. Reboot to restore stock.`
That confirms the hook reported the experimental binary mounted; it does not
identify the underlying failure. After disabling the trial module and rebooting,
the user initially expected stock camera to return to normal after reboot, but
clarified that they had **not yet rebooted** and had not confirmed recovery. The previously supplied trial is withdrawn; do
not re-enable, repackage, or retry it, or repeat the unsafe RAW attempt.
Static ELF checks and host simulations did not establish camera functionality.

## Follow-up: cameraserver could not start

The subsequent live log reports `init.svc.cameraserver=restarting`, repeated
`init: cannot execv('/system/bin/cameraserver') ... Permission denied`, and
SELinux `avc: denied { nosuid_transition }` from `init` to `cameraserver`.
The mounted test executable was not successfully started in that interval,
so the trial did not test the JPEG capture change. The denial is consistent
with executing a domain-transitioning binary from a nosuid mount; mount flags
were not captured, so verify those before making a definitive mount diagnosis.
Do not weaken SELinux, grant nosuid_transition, or repeat the trial. The user
has been asked to disable the module and reboot, but recovery is not yet
confirmed.

The checked-in kernel's `security/selinux/hooks.c:check_nnp_nosuid` asks
`mnt_may_suid` before a domain transition. `fs/namespace.c:mnt_may_suid` can
return false for `MNT_NOSUID`, a foreign mount namespace, or a user-namespace
mismatch. Thus the observed `nosuid_transition` denial establishes that this
kernel check failed, but it does not by itself identify which of those three
conditions applied. A safe alternative mount strategy has not been proven; do
not remove a mount security flag, weaken SELinux, or retry the withdrawn
module to test one. No 64 MP result was obtained.

A new **host-only** mount predicate (`mount-safety.sh`) and regression test
(`test_mount_safety.py`) reject missing, stacked, `nosuid`, `noexec`, or
namespace-mismatched test mounts. An unprivileged Linux mount-namespace test
confirmed that a bind of a `nosuid` tmpfs file retains `nosuid`, while a bind
from a suid tmpfs in the same namespace did not. This is not an Android device
or SELinux test, does not establish a safe replacement mount, and is not wired
into the withdrawn one-boot module. No new module is authorized for flashing.

The user then supplied init's mountinfo: `/data` was `rw,nosuid,nodev` and the
trial's bound `/system/bin/cameraserver` was also `rw,nosuid,nodev`, with the
candidate under `/adb/modules/surya_camera_service_trial`. This directly
explains the `nosuid_transition` denial, rather than merely suggesting it. The
reported shell and init mount namespaces differed; both user-namespace symlink
reads returned empty, which does not establish their cause. No change to
SELinux or `/data` flags is appropriate. A host test now checks this exact
mountinfo shape. The user was asked to disable the old module and reboot;
recovery was not yet reported.

## Follow-up: recovered stock and second mount strategy

The user reports `init.svc.cameraserver=running`, the expected stock binary
SHA-256 `c981ef97bba5eec1574374c1cd968145a23b5f3653b2d453e755c779a280c0fd`,
and `# CONFIG_USER_NS is not set` after recovery. A separate v2 prototype uses
a root-only, one-boot temporary tmpfs instead of bind-mounting directly from
`/data`; it never remounts `/data` or modifies SELinux policy. Before using the
binary, it checks init and script mount-namespace identity, the kernel config,
SELinux enforcing, stock files, labels, SHA-256, init-visible mount flags and
the tmpfs/bind identity. If any check fails it should skip or undo the mount.
It disables itself before mounting. Host tests simulate error paths and use a
real disposable Linux mount namespace; they do not verify Android policy,
init timing, device boot, automatic recovery, HAL stability, or 64 MP capture.
The v2 mount and the unchanged JPEG candidate have not yet been run on device.

Packaging run `49480358343` created v2 test artifact `16850268163` using the
same already-built JPEG candidate, not a second cameraserver compile. The
inner module ZIP SHA-256 is
`a37ddd9188ff70ef5a66e070cc775a18ef5a13d4111e15ed4a9a25c3e88900e7`.
Host and archive checks passed; the v2 hook, actual SELinux transition, stock
camera functionality during that boot, and full-size JPEG capture remain
untested on the user's device. It may skip itself or temporarily disable camera
functionality; rollback and boot recovery are not guaranteed by host tests.

## Device trial v2: JPEG result

The user reported v2 status `One-boot overlay passed mount checks; runtime
camera operation is not verified.`, and `init.svc.cameraserver=running`.
The running executable `/proc/1527/exe` had SHA-256
`d4649d973d1d2acfc2210801f8b40cb8c8126fcdd33f65d6f00abb42b2e653cd`,
confirming that the intended candidate process started. A subsequent T2
screenshot displayed `Tidak ada hasil dari HAL • kembali ke JPEG 4624x3472`
and preview at 4624 x 3472. The test APK's timeout can produce that message;
this alone does not establish the underlying cause or demonstrate an actual
64 MP result. Do not assume a HAL defect, repeat the trial, or call this a
working fix. Request captured contemporaneous logs before reboot if available.

### Bounded JPEG buffer experiment (not runtime validated)

The v2 device trial reached the candidate but failed JPEG capture. The framework
reported clamping its JPEG allocation to 48,163,592 bytes; a later vendor JPEG
aggregator import attempted to map 191,867,904 bytes and failed with EINVAL. It
is not established that these refer to the same allocation. The recorded camera
metadata lists 4624x3472 as the largest standard JPEG and 48,163,592 as the
maximum JPEG size. The pinned framework's existing fourfold area scaling,
without the nonprivileged clamp, computes exactly 191,867,904 bytes for
9248x6944. This motivates a bounded trial, not a confirmed diagnosis.

The trial limits the exception to the T2 package, camera 0, Surya vendor
revision df90a68016, exact requested and metadata sizes and a 192 MiB ceiling;
it does not grant privileged-client status or change RAW or SELinux policy.
A full-size allocation may still fail and the HAL's invalid-resolution message
is independently unresolved. Host predicate tests and static ELF checks cannot
validate actual capture or overall camera function. Reboot to stock before
installing a new trial and after testing.

### V3 device report: one 64 MP JPEG saved

The user reported a successful T2 capture with the v3 one-boot trial and supplied
its original JPEG. The screenshot reports a 9248x6944 requested and saved image.
Independent inspection of the supplied file found a JPEG frame of 9248x6944
(64,218,112 pixels), a valid end marker, and EXIF pixel dimensions matching the
frame; ImageMagick `identify -regard-warnings` read it successfully. This is
one observed successful file, not a proof of reliability, true full-resolution
sensor readout rather than scaling, or operation of other camera features.
The original image, metadata and device logs are private and are not committed.
No contemporaneous v3 log or independent process hash was supplied yet. Before
any production change, verify repeated captures and compare the full-resolution
file with a 16 MP image of the same detailed, stationary scene, then verify
normal camera features. The trial remains one-boot and T2-only.

### V3 provider crash and video-quality report

The user reported crashes and poor video quality while the v3 trial was active.
The submitted device log shows cameraserver running with candidate SHA-256
8e11db8a1b7d3d33fad4080cd952684101df0a219eeea9edb3e5ea7fe8fd697e.
At 16:04:11 the framework event list shows a connection to camera 0 while
camera 21 was still listed as connected; the disconnect event for camera 21
appears after the failure. The kernel reported IFE/CSID resource acquisition
failure (rc=-22), followed by SIGABRT in the vendor provider; the native stack
includes camera.qcom.so CSLAcquireHardwareHW and IFENode::AcquireResources.
The provider subsequently restarted. The overlapping connection is an observed
clue, not proof of cause, and the log alone cannot attribute the crash to the
v3 JPEG change versus session-lifecycle, vendor behavior, or another factor.
The visible log contains no identifiable video encoder configuration from the
reported recording, and the original video was not supplied; resolution, FPS,
bitrate, and the cause of the reported quality are not established. No raw
log, personal media, or unverified fix is included.

### T2 source findings after v3 crash report

On the pinned T2 Aperture source, CameraActivity's test-mode launcher starts
SuryaProActivity without explicitly waiting for the CameraX camera's closed
state. SuryaProActivity separately closes Camera2 devices on pause, selection,
and reset, then uses a fixed 350 ms delay to reopen, rather than waiting for
CameraDevice.StateCallback.onClosed. The framework event timeline observed above
is consistent with a possible handoff race, but it does not prove this source
path caused the vendor crash. A safe follow-up must synchronize actual release
and timeout/fail closed, including lifecycle and stale callbacks; merely adding
a longer delay does not prove resource release.

The pinned Aperture source defaults its video quality preference to FHD and
passes the selected quality to CameraX QualitySelector, falling back to a
supported quality if needed. These are source defaults, not evidence of the
actual recorded resolution, bitrate, encoder, focus, or exposure. No video
quality fix is established by the 64 MP JPEG change.

### T2 camera-handoff trial (experimental; device testing pending)

The source deliverable is `aperture-handoff.diff`, applied after the pinned
`Aperture-Surya-T2.patch` (Aperture base `c0b22441a59953f9f9f5bb5b1fb5079c4ce61caa`).
It bumps the test APK to versionCode 4 / `1.3-test2-handoff` and adds a
Camera2 handoff gate. The gate does not declare the camera idle merely because
`close()` was called: it tracks an outstanding open and live device identities
until the real `onClosed` callback. A 64-slot weak-reference ring remembers
recently closed device identities to reject a late `onOpened`; old references
are not kept alive by this history. Waits are bounded at eight seconds and
fail closed (no deliberate overlapping open) if idle is not reached. SuryaPro
reopen and camera-switch paths wait on that gate; the CameraX-to-Camera2 launch
waits for CameraX to reach CLOSED, and returning to CameraX is also gated.
This is experimental synchronization logic, not a kernel, HAL, or camera
quality repair.

The change trims the extra video-configuration overlay to camera 0 FHD
60|120 and camera 1 FHD 30. This is a metadata/UI configuration cleanup only;
it does not prove either mode works or deliver 60 fps. In particular, the
available 1080p minimum frame duration and vendor FPS tables remain unresolved.
It does not claim to improve video quality, bitrate, autofocus, or the reported
camera-server failure.

The host JVM regression test checks stale closed-device re-addition, stale
open handles, duplicate idle waiters, and 40 distinct device identities. Local
ECJ compilation/execution and compilation of the changed Android activity
against an Android API jar passed. The seven mount-safety/one-boot Python tests
also passed locally. These are source/host checks; they do not run Android
callbacks or exercise the device's vendor camera stack. CI run
[49553499756](https://github.com/cnykhubs/android_kernel_xiaomi_surya/actions/runs/49553499756)
completed successfully on commit `8ff66f89d42fbc75aaa0c0a5989aef7c46dd90e8`.
`build_handoff_trial` passed host `javac`/execution, APK build/signature and
versionCode 5 checks, and the pinned v3 ZIP checksum. It uploaded artifact
`16886490371`, `Aperture-Surya-T2-Handoff-EXPERIMENTAL`, containing the APK,
T2 patch, handoff diff, v3 one-boot ZIP, and `SHA256SUMS`. The handoff diff
SHA-256 is
`c90254a0d3d198744fff4e3fbd3fbacd2baec8be29dff95d131a82e8c8aec310`.
Artifacts `16862955930` (versionCode 3) and `16881679669` (versionCode 4) are
superseded; use only the latest artifact for this source iteration.

### Device-log follow-up and error triage

The user-submitted Termux capture is 6.1 MB / 48,419 lines, spanning
2026-12-15 20:31:35–20:35:16 local time. It contains 6,766 logcat `E` records,
mostly repeated proprietary CamX/CHI/provider diagnostics; severity `E` here
does not by itself mean a process crash. The file contains no
`FATAL EXCEPTION`, fatal signal, tombstone, or cameraserver death.

Ten SuryaPro `open` → `opened` → `closed` sequences appear across camera IDs
0, 1, 21 and 22. No SuryaPro `onError`/`onDisconnected` or handoff-timeout log
appears. Each observed open in this capture completed and then closed, and
CameraX reports camera ID 21 `CLOSED` before SuryaPro opens camera ID 0 at
20:32:53.537 / 20:32:53.627. This is encouraging evidence from one device
session, not a reliability claim or a comprehensive handoff test.

One actionable app defect is proven: `WindowLeaked` at 20:32:49.372 comes from
the resolution-mismatch `AlertDialog` in `SuryaProActivity.save()` as the test
app is relaunched. The follow-up source tracks the dialog, refuses to show it
when the activity is inactive/finishing/destroyed, and dismisses it on
`onPause`/`onDestroy`. CI built versionCode 5 / `1.3-test2-handoff-r1`; this
specific lifecycle correction still needs a fresh device reproduction test.

There is one kernel `CAM_ERR`: at 20:33:14.363, camera 22 is shutting down
with requests 74–78 being flushed; the kernel logs request 77 absent from the
input queue. The checked-in `cam_req_mgr_process_flush_req()` for
`CAM_REQ_MGR_FLUSH_TYPE_ALL` clears request IDs and resets the queue before
calling each device's `flush_req`; `cam_req_mgr_cb_add_req()` validates later
callbacks against that queue and returns `-ENOENT` when the request was flushed.
CamX then reports cancelled/error requests, completes sensor/HW release, and
CameraService disconnects camera 22; `SuryaPro.onClosed` follows at 20:33:14.530
and camera 21 opens afterward. This is consistent with a late request callback
during flush, not evidence by itself of a kernel crash or a broken handoff.
Changing the kernel to accept an unknown/flushed request would weaken queue
integrity, so no kernel change is justified by this trace.

Camera3 reports `No such device (-19)` / abandoned BufferQueue entries while
CameraX surfaces are being torn down at 20:34:46 and 20:35:05; the final
camera-0 close callback arrives at 20:35:06.178. The sequence is consistent
with cancellation during screen/surface teardown, but the log cannot prove
whether the user-visible recording was finalized correctly. CamX emits many
vendor `ERROR` diagnostics and pending-node dumps; those proprietary vendor
components are not source-controlled here, and no provider crash accompanies
them in this capture. Do not suppress these messages or patch kernel/HAL
behavior without a reproducible failing request and a source-level cause.

CameraX logs `No supported EncoderProfiles` for some camera/quality queries,
while also reporting AVC 30-fps profiles for supported sizes. Its fallback
behavior may handle unsupported camera/quality combinations; this capture does
not verify playback, bitrate, video quality, or 60 fps. Those remain outside
the handoff fix and require separate device tests.

### Follow-up from the user's 20:53 screenshot

The screenshot shows the front camera (ID 1) requested `5184x3880` and saved
`1920x1440`. `5184x3880` is the front sensor's pixel-array size, not an
advertised JPEG output. The pinned HAL advertises JPEG up to `2592x1940` for
ID 1. The first follow-up (versionCode 6) incorrectly hid the front-camera
vendor test instead of correcting it. The current change keeps that test choice
but maps it to the largest advertised JPEG size (`2592x1940`), so the app's
ImageReader requests a supported size rather than `5184x3880`. This addresses
the unsupported-size mismatch; it does not unlock a 20 MP front JPEG or prove
the HAL returns every advertised output at its nominal dimensions.

The corrected follow-up is versionCode 7 / `1.3-test2-handoff-r3`; CI build is
pending. Device retest remains pending. The mismatch dialog is still
intentionally shown if the HAL returns an image size different from the
selected output. The separate v5 dialog-lifecycle fix only prevents that
dialog leaking during an activity transition; it cannot make an unsupported
sensor size work.

The package uses the same test package name but is signed with a newly
generated per-run key, so it cannot update an installed build in place. The
APK and bundled v3 one-boot ZIP are experimental. The v3 ZIP is a separate,
legacy CameraService JPEG trial—not part of the handoff fix and not needed to
test the APK. Although one successful JPEG was reported, later device logs
showed a provider crash while that trial was active. Do not enable or flash
that ZIP for handoff testing; if it is already enabled, disable it in
KernelSU and reboot to stock first. For the APK-only test, no recovery or
kernel flashing is needed; remove the test APK to roll it back. Device testing
of handoffs, process death, and capture remains pending. Do not combine the ZIP
with other camera modules, and do not describe either item as a production or
persistent fix.

### Kernel/HAL triage follow-up: EEPROM CCI, CRM/ISP, and provider crash

No source-level root cause common to these events is established. A narrowly
scoped CRM queue-lock candidate is now present for compilation and testing; it
does not claim to fix the separate EEPROM timeout or provider crash.

- Surya's `arch/arm64/configs/surya_defconfig` enables `CONFIG_SPECTRA_CAMERA`;
  it does not enable `CONFIG_MSM_AIS`. The relevant CCI implementation for this
  build is therefore `drivers/media/platform/msm/camera/cam_sensor_module/cam_cci/`,
  not the separate AIS implementation. In the active CCI path,
  `cam_cci_wait()` waits up to `CCI_TIMEOUT` (1500 ms) for a queue report; on
  timeout it dumps registers only when `DUMP_CCI_REGISTERS` is enabled, flushes
  the master queue, clears pending report bookkeeping, and returns
  `-ETIMEDOUT`. The IRQ handler records a pending queue error on CCI error
  interrupts and distinguishes NACK (`-EREMOTEIO`) from other bus/queue errors
  (`-EIO`). The supplied EEPROM log records timeout and `rc=-110`, but does not
  include the CCI IRQ status/register dump needed to identify which hardware
  event failed to complete. `cam_eeprom_read_memory()` receives the EEPROM page
  map from packet/config data and logs slot 1, address `0x6e`, map 0 when its
  page write fails. The checked device tree and log do not establish the
  EEPROM's physical mapping or whether the missing report is caused by device,
  bus, power, or configuration. Increasing timeout or retrying a write would
  not be justified without that evidence.
- The request-manager path is separate. `cam_req_mgr_process_flush_req()`
  clears/flushes queued requests and `cam_req_mgr_cb_add_req()` rejects a
  callback whose request ID is no longer queued. The observed flush ID 39 then
  callback ID 38 (and similar IDs 61/77) fits a late callback after flush; it
  does not establish whether upstream ordering, vendor callback timing, or a
  synchronization defect caused the ordering. On the detailed 247.624 s
  sequence, camera 0 / IMX682 had acquired and started successfully; the CRM
  flush and `req 38 not found` occurred together, configuration returned
  `-ENOENT`, and sensor stop/release completed about 84 ms later. This is not
  evidence of IFE resource-acquire failure or provider crash for that event.

  A separate source concern is visible: the flush clears `in_q` while holding
  `link->req.lock`, but `cam_req_mgr_cb_add_req()` searches that same queue
  while holding `link->lock`; meanwhile queue scheduling and worker processing
  use `link->req.lock`. Thus the initial callback lookup is not serialized
  against queue mutation. This is a source-level synchronization gap, but it is
  not proven to cause this trace: when callback ID 38 is handled after the
  flush has completed, it should still be rejected as absent even with a shared
  lock. The patch now protects the callback's input-queue lookup with
  `req.lock` and retains `-ENOENT` for missing/flushed IDs. The worker still
  revalidates under the same mutex before modifying request tables, preventing
  an accepted callback from resurrecting a flushed request. This is a test
  candidate for the unsynchronized lookup, not a claim that the logged config
  failure is repaired. `test/camera/test_crm_queue_lock.py` checks these source
  invariants; it is not a runtime race test. Device stress testing must verify
  camera open, stream reconfigure/switch, close, and flush behavior before
  treating the change as a fix.
- The v3 crash audit describes an IFE/CSID acquire failure `rc=-22` followed by
  provider SIGABRT, with `CSLAcquireHardwareHW` and `IFENode::AcquireResources`
  in the native stack. The kernel's acquire path contains several independent
  `-EINVAL` validations and resource-reservation failures; the submitted
  report does not identify which branch returned the error. The overlapping
  framework connection is a clue, not proof. This report is not tied by logs
  to the EEPROM timeout or the CRM callback events, and no provider crash was
  found in the separate handoff capture.

Workflow run [49558297793](https://github.com/cnykhubs/android_kernel_xiaomi_surya/actions/runs/49558297793)
completed successfully. Its `build_handoff_trial`, `package_v2`,
`package_v3`, and `inspect` jobs passed; the generic `package` job was skipped.
This validates the workflow's APK checks and artifact packaging only. It is
not a kernel build, HAL test, device boot, or validation of camera behavior.
Any future CCI diagnosis should capture the active driver's IRQ status and
register dump at failure, plus the exact EEPROM packet/map and power sequence;
ISP diagnosis needs the full acquire request and kernel/vendor log around the
first failing IFE/CSID reservation. Until then, these remain separate,
unresolved symptoms. The CRM lock candidate now has a successful kernel
build/package; do not treat it as a fix until the documented device stress test
passes and the logged event is understood.

### CRM queue-lock candidate build result

Commit `0d5d0d22adbc0cf5b15c07e61b2607b4e9321898` adds the narrow queue-lookup
mutex guard, source-contract tests, and the device-test checklist in
`CRM_QUEUE_LOCK_TEST.md`. All four local source-contract tests passed. CI run
[49561174387](https://github.com/cnykhubs/android_kernel_xiaomi_surya/actions/runs/49561174387)
completed successfully: the source test passed, the Surya `Image.gz-dtb` build
passed, and the workflow packaged and verified the AnyKernel3 installer against
the built kernel and DTB. The candidate test ZIP is the artifact
`Surya-KernelSU-Next-AnyKernel3-0d5d0d22.zip` (21,427,558 bytes); the matching
kernel outputs/config are in artifact
`surya-KernelSU-Next-r584948b-0d5d0d22adbc0cf5b15c07e61b2607b4e9321898`.
Download artifacts from the linked Actions run. The ZIP is a persistent kernel
installer, not a one-boot module; keep the stock boot/recovery route available.
A successful compile/package is not a device boot or camera validation. The
request-38/flush-39 error may remain expected cancellation, and EEPROM timeout
and provider crash are unchanged and unresolved.

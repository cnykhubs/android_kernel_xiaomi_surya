# Camera log audit — 2026-12-15 submissions

This review treats the two uploaded files as separate capture sessions and does
not merge their symptoms. The handoff log contains kernel boot output followed
by logcat; many early kernel lines appear a second time in the logcat section.
Repeated copies below are counted as one event.

## 1. EEPROM / CCI timeout — `surya-handoff-test.txt`

Two distinct boot-time failures are present:

| Kernel uptime | CCI wait | EEPROM operation |
|---|---|---|
| 10.773388 s | CCI0, master 1, queue 0 report timeout | slot 1, address `0x6e`, map 0 page write returns `-110` |
| 12.320388 s | CCI0, master 1, queue 0 report timeout | same slot/address/map page write returns `-110` |

Each chain continues through `cam_cci_transfer_end`,
`cam_cci_data_queue`, `cam_cci_i2c_write`, and
`cam_eeprom_driver_cmd` (`Failed in eeprom pkt Parsing`). The logcat copies
appear at 16:45:35.073 and 16:45:36.620; they are not two additional retries.
The interval between the kernel events is about 1.547 seconds, consistent with
the configured 1.5-second report wait plus surrounding work.

There is no CCI IRQ status/register dump in either supplied file, and no logged
M1 NACK/queue-error diagnostic at those events. The logs establish a missing
queue report and a failed EEPROM page write; they do **not** show whether the
cause is a missing device response, bus/power state, incorrect EEPROM packet or
map, or another controller condition. Subsequent camera/sensor operations in
the log do not prove that calibration was successfully read or that this
EEPROM address maps to a specific physical component.

## 2. CRM request failures during flush / shutdown

These are session/request-lifecycle events, separate from the EEPROM errors.

- **Request 61, handoff log:** the CRM/ISP logs flush ID 61 and report the
  context's last-applied ID 59, reported ID 58, and buffer-done ID 57. The CRM
  worker then reports request 61 absent for `cam-actuator`. Flush is logged
  again; sensor stop and hardware release succeed. This shows the callback or
  work item arrived after the queue no longer contained ID 61. It does not
  identify who initiated the flush or prove a lock race.
- **Request 38, handoff log:** camera 0 / IMX682 has `Acquire HW successful`
  and `CAM_START_DEV Success`. At 247.624108 s, CRM logs flush ID 39; 32
  microseconds later the callback reports request 38 absent, ISP config fails,
  and core returns `-2` (`-ENOENT`). A second flush follows. `CAM_STOP_DEV`,
  hardware release, sensor power-down, and `CAM_RELEASE_DEV` all succeed; the
  next logged camera acquisition/start also succeeds. Thus this event is not
  evidence of an IFE acquire failure or provider crash. The ordering is
  consistent with configuration arriving after a teardown flush; the log does
  not prove why that ordering occurred.
- **Request 77, Aperture log:** Camera 22 begins disconnect at 20:33:14.325.
  CamX then dumps pending framework requests 73–77; at 20:33:14.360 CRM flushes
  through ID 78, and at 20:33:14.363 `cam_req_mgr_cb_add_req()` finds ID 77
  absent. CamX reports request errors for pending frames; Camera3 disconnects,
  CRM flushes again, and sensor stop/release complete successfully. This is
  strong temporal evidence that the missing ID is observed during teardown and
  cancellation. It is not proof that the provider crashed, nor that accepting
  request 77 would be safe.

The kernel source also reveals that the callback's first queue lookup uses
`link->lock`, while queue clearing and later worker lookups use
`link->req.lock`. That is an independent synchronization concern. The log
sequences above occur at/after flush and do not establish that this mismatch
caused the missing IDs. A mutex around the first lookup cannot make a request
that has already been flushed present; flushed IDs must remain rejected.

## 3. Provider crash report versus supplied raw captures

The v3 SIGABRT / `AcquireResources rc=-22` account in `AUDIT.md` is a separate
reported event. Neither uploaded raw file contains an identifiable provider
SIGABRT/SIGSEGV, fatal signal, tombstone, or provider-death/restart record. The
Aperture capture contains many vendor CamX/CHI messages at error severity and
pending-node dumps, but those are not themselves proof of process termination.
It also contains an app `WindowLeaked` at 20:32:49.372 attributed in the stack
trace to `SuryaProActivity.save()`; this is distinct from the native-provider
crash report.

The supplied raw logs do not identify which kernel IFE/CSID validation or
resource reservation returned `-EINVAL` in the separate v3 report. Without
that original crash log, the complete acquire packet, and the first failing
resource diagnostic, the crash cannot be traced to this kernel source or
linked causally to the CCI/CRM events.

## 4. Assessment of the previously built CRM-lock candidate

Commit `0d5d0d22` and artifact
`Surya-KernelSU-Next-AnyKernel3-0d5d0d22.zip` were produced before this
full cross-log correlation. The source change serializes one CRM queue lookup;
it does not correct the post-flush semantics visible in requests 38, 61, or 77,
and no supplied log proves that it fixes any reported failure. The successful
CI build and package checks establish buildability only, not a camera repair.
**Do not flash or describe that artifact as a fix for these logs.** No causal
kernel/HAL repair is established by the supplied evidence.

## Evidence needed to reopen a targeted fix

1. For EEPROM: reproduce with CCI register/IRQ status captured at failure,
   plus the exact EEPROM packet/map and contemporaneous power/clock sequence.
2. For CRM: capture the requester that initiates the flush and callback/work
   timestamps for the same request ID, including whether the framework session
   is already disconnecting.
3. For the v3 crash: provide the raw tombstone/log around `AcquireResources`,
   the full acquire request and the first kernel IFE/CSID reservation error.

Until then, preserve all error messages and reject unknown/flushed requests;
do not invent EEPROM calibration data or treat the separate symptoms as one
failure chain.

## Follow-up source fix candidate

The audit's earlier caution remains: temporal log order does not establish
causation. Independently, source inspection shows the callback reads `req.in_q`
under `link->lock`, while queue insertions, flush/clear, and worker-side
validation use `link->req.lock`. The current candidate serializes that initial
lookup with the queue's mutex and keeps the worker's second validation. It does
not turn a flushed request into a valid request; the cancellation/`-ENOENT`
behavior is retained. Static checks verify this source contract. This narrow
race fix is aimed at concurrent queue access, not the separate CCI EEPROM
failures or v3 provider crash; build and device testing are still required.

The focused CRM candidate was cross-compiled and packaged successfully by CI
for commit `e0e2b53871a3dfc539329ffb407991fb1a3180c3` (run
[49565070845](https://github.com/cnykhubs/android_kernel_xiaomi_surya/actions/runs/49565070845),
artifact `Surya-KernelSU-Next-AnyKernel3-e0e2b538.zip`). This makes a matching
kernel installer available for controlled testing, not a validated repair.
The artifact download through this sandbox failed with an EOF from GitHub's
artifact-blob host; it remains available in the run's Artifacts UI. Device
validation is still outstanding.

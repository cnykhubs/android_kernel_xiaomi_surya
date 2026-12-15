# CRM input-queue lock test candidate

## Scope

The candidate serializes `cam_req_mgr_cb_add_req()`'s initial `in_q` lookup with
`cam_req_mgr_process_flush_req()` using the queue's existing `link->req.lock`.
Unknown or already-flushed request IDs continue to return `-ENOENT`; this does
not accept, replay, or resurrect canceled requests. It addresses an observed
source-level unsynchronized read, but is **not yet proven to fix** the logged
request-38/flush-39 failure or the separate EEPROM/provider symptoms.

## Source check

From the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s test/camera -p 'test_crm_queue_lock.py' -v
```

These four checks verify lock placement, flush-side lock use, preservation of
`-ENOENT`, and the worker's later request-table revalidation. They are static
source-contract tests, not a runtime race/deadlock test.

## Device test plan

Use only the artifact built from the matching candidate commit and keep a
known-good stock boot/recovery route available. Do not combine with camera
modules or the old one-boot CameraService JPEG experiment.

1. Confirm the device is Surya and record the stock kernel build/hash first.
2. Boot the candidate and check boot completion, SELinux enforcing, and that
   the camera provider/camera service remain alive.
3. Exercise all available rear and front cameras: open preview, capture a
   normal JPEG, switch cameras, reconfigure streams, background/foreground the
   app, and close. Repeat the sequence, including quick close/reopen while a
   request is pending, for at least 20 cycles.
4. Collect `dmesg` and logcat for the full run. Check for lockdep/deadlock
   warnings, hung tasks, camera provider restarts, stuck camera sessions, and
   unexpected loss of other camera IDs. Keep existing error messages intact.
5. If the request-38/flush-39 sequence reproduces, verify that it still rejects
   the canceled request without deadlock, provider crash, or failed cleanup.
   This patch does not claim the expected cancellation error disappears.
6. Reboot to stock and verify normal camera operation after the candidate test.

Passing the source checks or kernel build is not device validation. Do not
promote the candidate to a daily/production kernel unless the repeated device
checks pass and the actual event behavior is understood.

## Candidate build

The source candidate at commit `e0e2b53871a3dfc539329ffb407991fb1a3180c3`
passed all four static checks and the CI kernel build/package verification in
run [49565070845](https://github.com/cnykhubs/android_kernel_xiaomi_surya/actions/runs/49565070845).
The test installer is the run artifact `Surya-KernelSU-Next-AnyKernel3-e0e2b538.zip`.
Download it from that run's **Artifacts** section and verify the device model,
archive name, and commit before installation. It is a persistent AnyKernel3
installer, not a one-boot overlay. Keep stock/recovery access ready. The CI
result establishes compilation and package integrity only; it is not device
boot, camera, cancellation, or stability validation. Do not flash it as a fix
for the unrelated CCI/EEPROM timeout or provider-crash report.

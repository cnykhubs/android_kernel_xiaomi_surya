# CameraService build audit

Status: **no baseline ELF, patched ELF, or validated flashable module has been produced.** Do not use the earlier QCFA probe for RAW capture.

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

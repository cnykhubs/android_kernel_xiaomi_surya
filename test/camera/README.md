# Surya CameraService: full-array JPEG and RAW session experiments

This is a development kit, **not** a flashable module or a resolution unlock. It
applies to `frameworks/av` at the revision in `../build-manifest.xml`. It does
not patch the uploaded executable, change the kernel, or add camera privileges.

The experimental build now applies `experimental-surya-jpeg.diff`: only the
isolated `id.surya.aperture.test2` package, camera 0, the pinned Surya vendor
revision, and a 9248 x 6944 JPEG surface bypass dimension rounding. It does
not modify other clients or RAW, enable a vendor operation mode, or establish
that CHI will accept the stream. The earlier strict JPEG rejection remains a
host regression test but is not part of the experimental build. Buffer sizing,
provider crash risk, and actual capture remain unverified. **Do not flash this
experiment or call it a 64 MP fix based on host or build results.**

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
rejection block with stub metadata and binder responses. A second harness
runs the new Camera3Device block with mock streams and checks cancellation
and HAL calls. Neither test builds the platform or runs a HAL. Cases include
unlisted sensor sizes, missing pixel metadata, ordinary requests and simulated
full-size JPEG entries for both lenses.

## Platform preflight and conditional build

`build-cameraserver.yml` pins all 1,144 public manifest projects and adds one
candidate vendor project missing from the public XML. It checks the two vendor
libraries against the crash Build IDs before use. This identifies those two
libraries, **not** the exact vendor tree used by the nightly. Do not redistribute
vendor binaries. The vendor checkout is never archived.

The hosted job initializes the manifest, syncs `frameworks/av`, runs host tests,
and reads the uploaded stock ELF and library map without executing them. A
successful preflight is not a successful Android build. Inspect the job steps:
below 65 GiB free the job stops. Between 65 and 250 GiB it uses a reduced
checkout with sparse Linux toolchains. In that disposable checkout, Finder's
`.find-ignore` markers exclude `frameworks/base/tests`,
`frameworks/base/core/tests` and ART test subdirectories containing Blueprint
files from source discovery. The required
`art/test/Android.bp` exports and all source data remain available.
`pruned-graph.txt` records the excluded directories and Blueprint counts. This
is an experiment, not evidence those modules are unneeded; a missing dependency
of the camera target must fail rather than be stubbed. `complete_inputs.py` can sync additional
pinned projects on the same runner if Soong reports missing paths. Missing
modules are deferred to Ninja (`ALLOW_MISSING_DEPENDENCIES=true`); missing
inputs on the actual target path must still fail the build. Larger runners use
the full manifest. `cameraserver-preflight-reports` contains no executable.

For a separate disposable Android tree that is **already populated**, use the
manifest from the report or generate it with `prepare.py`. The standalone XML
contains absolute remote URLs. Use the matching vendor checkout and a clean
`frameworks/av`. From the kernel repository:

```bash
python3 test/camera/prepare.py /tmp/surya-pinned.xml
python3 -m unittest discover -s test/camera
# Only after syncing the complete tree, with a fresh result path:
test/camera/build-platform.sh /path/to/android /path/to/new-results
```

The script uses `lineage_surya-bp1a-user` to match the reported device build,
checks critical revisions and builds patched `m cameraserver` once. It applies
the patches before platform setup and reverses them on exit. Use disposable
build outputs: Soong intermediates and `system/bin/cameraserver` in the product
output can still be patched. Never flash these outputs. The patched ELF is
compared directly with the pinned stock phone ELF: architecture, interpreter,
Android API, direct dependencies in load order, and no new imported symbols.
It must differ from stock and contain the RAW guard diagnostic. There is no
separately built baseline: differences caused by the patch cannot be isolated
from build configuration differences. Static checks cannot prove runtime ABI
compatibility, proprietary pipeline support, or that a capture will succeed.

## One-boot packaging

Only after the patched platform build and stock ELF checks pass, `package.py`
reads `patched` from the result directory, rechecks it against the pinned stock
binary, and creates `Surya-CameraService-OneBoot.zip`. The Actions artifact is a
wrapper, **not** the module. Never install source files, a development
archive, an old QCFA probe, or a raw `cameraserver` binary.

The trial is for early KernelSU Next, SELinux Enforcing, the exact surya
nightly and unmodified CamX settings. Do not combine it with other camera
modules. It consumes `armed` and creates `disable` before trying a bind mount;
it does not restart services, write system partitions or install policy rules.
A disabled module alone does not prove it ran successfully. Inspect
`/data/adb/modules/surya_camera_service_trial/status.txt` and compare the
mounted `/system/bin/cameraserver` SHA-256 with the candidate. A mount does
not prove the process started or the camera works. A second reboot removes
the temporary mount; verify the stock SHA-256 in `oneboot/guard.sh` afterwards.
If startup fails, use KernelSU safe mode to skip modules. Do not re-enable
the trial or repeat the full-size RAW session that crashed the vendor HAL.

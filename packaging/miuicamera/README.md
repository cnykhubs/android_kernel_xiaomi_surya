# Surya MIUI Camera — experimental KernelSU Next app layer

This is a local packager, **not** a flashable module, ROM build or kernel patch.
`build.py` expects a trusted checkout or source ZIP from
[Android-Dumps/poco/surya](https://gitlab.com/Android-Dumps/poco/surya), with
actual files rather than Git LFS pointers. It does not download anything.
No Xiaomi binaries are included. Use a single firmware revision. The device
and manifest markers are sanity checks, not verification of the source or APK signature.

## GitHub Actions (no local ROM download)

Open **Actions → Build Surya MIUI Camera module**. A push changing the
camera workflow or Python scripts builds it separately from AnyKernel3.
Use **Re-run jobs** on a previous run to retry the same revision. Manual
dispatch is also available once the workflow is on the default branch.

The standard Ubuntu runner tries Xiaomi CDN endpoints for the same pinned
Global release. It checks the ROM checksum, runs the packager, then checks the
module layout, APK signature and package name. It publishes only the test module
as a direct ZIP artifact for seven days. In a public repository that artifact
is public to signed-in GitHub users. Neither the ROM nor signing keys are
stored in the repository. A successful job is not a hardware test.

## Recovery ZIP on a remote runtime (slow connections)

Open `Surya_MIUI_Camera.ipynb` in Google Colab and run the single cell in a fresh
hosted CPU runtime. It includes the two Python scripts, so no repository clone
or ROM upload is needed. Do not use a local runtime if bandwidth is limited.
The runtime downloads Xiaomi's full V14.0.2.0.SJGMIXM Android 12 recovery
ZIP and checks the MD5 listed for `surya_global` in the
[firmware metadata](https://github.com/XiaomiFirmwareUpdater/miui-updates-tracker/blob/master/data/latest.yml).
MD5 is an integrity check, not a signature. The notebook does not access Drive.
Both scripts are written to `/content/surya-miui-camera` on each run. Rerun
in the same runtime to reuse a verified ROM or download the completed module
again. If a step fails, copy the last error line, including the exit code.
Only the resulting test module is offered to the browser. If automatic download
is blocked, download the `Surya-MiuiCamera-...-KSU-test.zip` file from the
Colab Files pane. Delete the runtime after downloading.

Alternatively on Linux with Python 3, `brotli`, `e2fsprogs` and at least 12 GiB
free, run `python3 recovery.py` from this folder. It reuses an existing matching
ROM in the working directory. Supports full block OTAs with ext4 partitions
and `new.dat` or `new.dat.br`, not incremental OTAs, EROFS or `payload.bin`.
This tool was tested on synthetic archives, not the stock ROM or hardware.
Never flash the recovery ROM to install this module.

## Build from an unpacked dump

Run with Python 3.9+ on a computer or in Termux (no root needed). Example in
Termux after `pkg install python` and `termux-setup-storage`:

```sh
cd ~/storage/downloads
python build.py surya.zip
```

Replace `surya.zip` with the actual source ZIP filename or path to a directory.
The dump must contain unpacked partition trees (not `super.img` or a recovery
OTA), including `build.prop`, a single MIUI Camera APK, and ARM64 camera
libraries. The packager preserves the APK bytes, copies app-local ARM libraries
and selected JNI libraries, and includes `device_features/surya.xml` if found.
It refuses to overwrite existing output. Do not rename another device's files
or substitute a different device profile to get past a failed check.

## Test and remove

Back up data and confirm your existing ROM camera works first. Use Android 15
on **surya** with KernelSU Next and working systemless mounts (a mount
metamodule if required by your setup). In the manager's Modules tab, install
`Surya-MiuiCamera-KSU-test.zip` and reboot. Do not flash via recovery. Keep
Aperture installed. Grant ordinary camera/microphone permissions when prompted.
If the app is missing, check the mount provider. If it crashes, disable/remove
`surya_miuicamera` in the manager and reboot. Never disable SELinux for this.

The APK runs as a non-privileged system app. No camera HAL, platform framework,
privileged permission grants, init services or SELinux rules are replaced.
Stock MIUI may require missing Xiaomi frameworks, private native libraries,
privileged permissions, or vendor-specific camera extensions. This packaging
step cannot guarantee startup, auxiliary lenses, 64 MP, HDR or video recording.
For compatibility review, record the dump revision, the builder's output and
an app launch log (`adb logcat -d -b crash`), removing unrelated personal data.

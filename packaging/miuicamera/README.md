# Surya MIUI Camera — KernelSU Next module

A **systemless KernelSU Next module** that installs the stock MIUI Camera app on
**POCO X3 NFC (surya)** running an **AOSP / LineageOS 22 (Android 15)** ROM,
without rebuilding the ROM.

It is an *app-layer* module: it overlays the MIUI Camera APK, its app-local ARM
native libraries, the selected JNI libraries and the device feature XML onto the
existing system. It never replaces the ROM's camera HAL, global libraries,
platform framework, privileged permission grants, init services or SELinux
policy.

> **Status: experimental.** This packaging step cannot guarantee the app starts,
> and it cannot guarantee auxiliary lenses, 64 MP, HDR, portrait or video
> recording. Xiaomi's camera app may depend on MIUI frameworks, private native
> libraries, privileged permissions or vendor camera extensions that are absent
> on AOSP. Keep the ROM camera (Aperture) installed as a fallback.

## What the module contains

| File | Purpose |
| --- | --- |
| `module.prop` | KernelSU Next module metadata (`id=surya_miuicamera`). |
| `customize.sh` | Install guard: requires KernelSU Next, Android 15 (SDK 35) and `surya`; refuses to shadow another `com.android.camera`. |
| `system/app/SuryaMiuiCamera/...` | The MIUI Camera APK, its app-local `lib/arm64` + `lib/arm` libraries, and the JNI libraries. |
| `system/etc/device_features/surya.xml` | Device feature flags copied from the dump. |
| `system.prop` | Compatibility properties (device identity + MIUI feature markers). |
| `sepolicy.rule` | Baseline SELinux allow rules for Enforcing mode. |
| `post-fs-data.sh` | Early-boot hook: permissions + defensive device-identity reset. |
| `service.sh` | Late-boot hook: optional camera HAL restart (off by default). |
| `uninstall.sh` | Removes the properties the module sets when uninstalled. |

## Building from a local dump

Run with Python 3.9+ on a PC or in Termux (no root needed). The source must be
a **complete Surya partition dump** (extracted from
[Android-Dumps/poco/surya](https://gitlab.com/Android-Dumps/poco/surya), with
real files, not Git LFS pointers), or the official Xiaomi recovery ZIP handled
by `recovery.py`. It must include `build.prop`, a single MIUI Camera APK and
ARM64 camera libraries.

```sh
cd packaging/miuicamera
python3 build.py /path/to/surya-dump
# -> Surya-MiuiCamera-KSU-test.zip
```

The packager refuses to overwrite existing output and validates the APK bytes,
the ELF headers of every bundled library, the device marker in `build.prop`,
the APK package name and the device feature XML.

## Building from the official recovery ROM

`recovery.py` downloads the pinned **Surya Global V14.0.2.0.SJGMIXM** recovery
ZIP, verifies its MD5, reconstructs the `system`/`product`/`system_ext`/`vendor`
ext4 images from the block-transfer list, extracts only the camera inputs and
runs the same packager. On a machine with Python 3, `brotli`, `e2fsprogs` and
~12 GiB free:

```sh
python3 recovery.py
# -> Surya-MiuiCamera-V14.0.2.0.SJGMIXM-KSU-test.zip
```

It reuses an existing matching ROM in the working directory and supports full
block OTAs with `new.dat` / `new.dat.br` (not incremental OTAs, EROFS or
`payload.bin`). No Xiaomi binary is stored in this repository.

## GitHub Actions

Open **Actions → Build Surya MIUI Camera module**. A push that touches the
camera workflow or the Python scripts rebuilds the module separately from
AnyKernel3. It fetches and MD5-checks the pinned Global release, runs the
packager, validates the module layout, APK signature and package name, then
publishes only the test ZIP as a 7-day artifact (public to signed-in users in a
public repo). A successful run is **not** a hardware test.

The Colab notebook (`Surya_MIUI_Camera.ipynb`) embeds `build.py` and `recovery.py`
verbatim; `test_recovery.py` asserts they stay in sync. After editing either
script, regenerate it with `python3 generate_notebook.py` before committing.

## Installing

On **surya** with KernelSU Next and working systemless mounts (a mount
metamodule if your setup needs one), in the manager's **Modules** tab:

1. Install `Surya-MiuiCamera-*-KSU-test.zip` and reboot. Do **not** flash via
   recovery.
2. Keep Aperture installed. Grant ordinary camera/microphone permissions when
   prompted.
3. If the app is missing, check the mount provider. If it crashes, disable
   `surya_miuicamera` in the manager and reboot.

SELinux must stay **Enforcing**. Do not disable it for this module.

## Android 15 / AOSP compatibility notes

- The APK targets Android 12 (SDK 31/32). AOSP 15 still installs it as a system
  app; the app runs in the `platform_app` domain because it lives under
  `/system/app` (non-privileged).
- `system.prop` sets device-identity and MIUI feature-marker properties so the
  app recognises `surya` and enables its feature set. Comment out any line you
  do not need.
- The app links against the ROM's `libcamera_client`, `libgui`, `libui`,
  `libandroid_runtime`, … which differ between Android 12 and 15. Symbol/ABI
  mismatches can cause native crashes that this module cannot fix without
  bundling MIUI's own libraries (which would then clash with the ROM HAL).
- Missing MIUI framework resources can raise `Resources.NotFoundException` in
  some features even when the app opens.

### Tuning SELinux

`sepolicy.rule` is a baseline. If the camera misbehaves under Enforcing,
collect the denials and extend the rules:

```sh
adb shell dmesg | grep avc
adb shell dmesg | grep avc | audit2allow   # on a host with policycoreutils
```

Add the resulting `allow` lines to `sepolicy.rule` (or remove any line that
makes module loading fail because a type is unknown on your build), then rebuild.

### Optional camera HAL restart

Some HALs cache device feature flags at start. To force a restart of the camera
provider after the module mounts, set the persistent flag and reboot:

```sh
resetprop persist.surya.miuicamera.restart_hal 1
```

It is off by default.

## Reporting a problem

Record the dump revision, the builder output and an app launch log
(`adb logcat -d -b crash`), removing unrelated personal data, and open an issue
with the device/ROM details.

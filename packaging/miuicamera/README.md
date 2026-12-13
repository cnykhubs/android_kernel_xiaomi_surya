# Surya MIUI Camera — experimental KernelSU Next app layer

This is a local packager, **not** a flashable module, ROM build or kernel patch.
Its only intended input is a trusted checkout or source ZIP from
[Android-Dumps/poco/surya](https://gitlab.com/Android-Dumps/poco/surya), with
actual files rather than Git LFS pointers. It does not download anything.
No Xiaomi binaries are included. Use a single firmware revision. The device
and manifest markers are sanity checks, not verification of the source or APK signature.

## Build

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

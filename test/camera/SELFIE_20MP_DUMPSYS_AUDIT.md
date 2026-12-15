# Front-camera 20 MP capability audit

## Input and provenance

Reviewed `/tmp/arena-coding-uploads/surya-handoff-test.txt`, the `DUMPSYS
CAMERA` section captured Tue Dec 15 17:27:54 WIB 2026. The file explicitly
reports the v3 one-boot overlay as mounted and a running cameraserver SHA-256
of `8e11db8a1b7d3d33fad4080cd952684101df0a219eeea9edb3e5ea7fe8fd697e`.
This is **not a stock-camera-server capture**. The dump reports no active
camera client at collection time; it contains static characteristics, not a
successful 20 MP capture result.

## Camera ID 1 (front) findings

The relevant static block is `Camera HAL device device@3.5/legacy/1 (v3.5)`.

| Characteristic | Reported value | Meaning / limit |
|---|---|---|
| Facing | Front | Confirms this is camera ID 1. |
| `android.sensor.info.pixelArraySize` | `5184 x 3880` | Physical pixel-array dimensions. This alone does not prove an output mode. |
| `android.sensor.info.activeArraySize` | `[0, 0, 2592, 1940]` | Standard active array currently exposed by the HAL. |
| `android.scaler.availableStreamConfigurations` | JPEG format 33 output max `2592 x 1940` | Standard Android Camera2 stream list does not expose the full-size JPEG. |
| `android.request.availableCapabilities` | 9 capabilities, no `ULTRA_HIGH_RESOLUTION_SENSOR` | No standard Android maximum-resolution sensor capability is advertised. |
| `android.jpeg.maxSize` | `15,085,448` bytes | HAL's reported JPEG maximum-buffer characteristic; does not by itself prove the full-size path works. |
| `xiaomi.scaler.availableStreamConfigurations` | includes `[33 5184 3880 0]` | Xiaomi vendor-specific stream metadata explicitly lists a 5184 x 3880 JPEG-format entry. |
| `xiaomi.scaler.availableLimitStreamConfigurations` | also includes `[33 5184 3880 0]` | The vendor's limited-stream list also includes that full-size JPEG entry. |

The same Xiaomi vendor stream list includes full-width JPEG entries at
`5184 x 2916` and `5184 x 2332`. The full-resolution tuple is therefore not
just an inference from the sensor pixel-array size: the vendor-specific stream
metadata directly lists it. However, it is absent from the standard Android
stream list, and the dump does not show that a session configured with that
vendor-only size was accepted or returned a 20 MP buffer.

## Corrected assessment

The earlier summary that “the HAL only offers 2592 x 1940” was incomplete. More
precisely: **the standard Android Camera2 stream list tops out at 2592 x 1940,
while this v3-active dump's Xiaomi vendor-specific stream lists include a
5184 x 3880 JPEG.** This points to a likely interface mismatch: a generic
Camera2 app/framework path follows standard stream metadata and can round the
requested size down, while Xiaomi's vendor camera path may use its private
stream metadata and accompanying configuration.

The existing handoff app patch maps the front-camera test to the largest
standard JPEG size. That is a safe compatibility correction, but it does not
exercise this Xiaomi vendor-only 20 MP entry. The previous request for
5184 x 3880 returning/saving 1920 x 1440 is consistent with the generic path
being rounded or otherwise reconfigured; this dump alone cannot distinguish
which stage changed the size.

A narrowly gated test should target only camera ID 1, the isolated test client,
the exact Surya/vendor build, JPEG/BLOB `5184 x 3880`, and a matching Camera2
stream-rounding bypass. It must also record the size actually delivered by the
HAL and inspect the saved JPEG dimensions. Do not globally add 5184 x 3880 to
the standard public stream list or treat the vendor tuple as proof of stable
capture. The v3 changes documented in this repository are gated to camera ID 0
for their JPEG experiment; still, the current dump is v3-active and cannot
serve as a clean stock baseline.

## Is a stock comparator required now?

No additional log is needed to establish the key discrepancy or to identify a
narrow camera-ID-1 experiment: the existing dump already provides both
standard and Xiaomi-specific stream lists. A stock comparator is needed only
before claiming that the same vendor metadata and framework behavior are
present with the module disabled, or before attributing the downgrade to stock
CameraService rather than to the v3-active setup.

If that attribution is required, the missing comparator is **not another
unfiltered logcat**. It is a stock-boot `dumpsys media.camera` for camera ID 1
with the same static fields (active/pixel array, standard capabilities and
stream configurations, Xiaomi scaler and limit-stream configurations), plus
one controlled front JPEG attempt that records requested size, configured
Camera3 stream size, capture result/buffer dimensions, and the resulting JPEG
width/height. Keep the v3 overlay disabled and reboot to stock before collecting
that comparison. Until such a test, classify the private 20 MP route as
advertised by vendor metadata but unvalidated at runtime.

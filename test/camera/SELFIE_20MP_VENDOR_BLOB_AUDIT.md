# Front selfie 20 MP: pinned CamX JPEG-path static audit

## Inputs and identity

This is static inspection of the exact Surya vendor files pinned by
`test/camera/prepare.py`, not inspection of device execution or a replacement
for proprietary source.

| Blob | SHA-256 | ELF Build ID |
|---|---|---|
| `camera.qcom.so` | `6e3136205ece4eef821f32a7a23458d87d5756db2d1adf587a660489bdb02893` | `3af4a2320351e7391639213437f6e06d` |
| `com.qti.chi.override.so` | `137fef8b5cdef504c99bfbb39c5c7b33ae0b76b78add45556790a5d3fb5ae906` | `65b2f80e798c0c4ecd0d3a0bbe6e8a45` |

The CamX HAL's `.gnu_debugdata` is LZMA-compressed and contains a mini ELF with
local function symbols. These symbols let us associate two relevant literal
messages with JPEG-node code without claiming that either message occurred on
the phone:

| Literal / address in `camera.qcom.so` | Static containing function | What it identifies; what it does not prove |
|---|---|---|
| `JPEG Enc Buffer Negotiation Failed, W:%d x H:%d!` literal at `0x61fd5`, xref instruction at `0x39d198` | `CamX::JPEGEncNode::ProcessingNodeFinalizeInputRequirement(… )` (`0x39cc98`, 2464 bytes) | CamX has an explicit failure-reporting path during JPEG-node buffer negotiation. It does not prove that this path was reached for the selfie request. |
| `JPEG Encoder FAILED result %d , output size %d` literal at `0x4d350`, xref instruction at `0x39edac` | `CamX::JPEGEncNode::ExecuteProcessRequest(… )` (`0x39e540`, 14152 bytes) | CamX has a separate JPEG processing/encode failure path. It does not prove encode failed in the reported capture. |

The function addresses above are virtual addresses from the pinned ELF. The
first literal is referenced from the buffer-negotiation function; the second
from request execution. This narrows the internal stages that should be
correlated with a missing BLOB, but does not justify changing CameraService's
allocation, HAL metadata, or the sensor configuration by guesswork.

### CHI/QCFA diagnostic paths (suggestive only)

The CHI override mini ELF also maps several QCFA messages to local functions:

| Literal | Static containing function | Evidentiary limit |
|---|---|---|
| `OverrideUsecase for FeatureQuadCFA, num_streams = %d` (`0xe250`) | `FeatureQuadCFA::OverrideUsecase` (`0xaee98`) | Identifies a QCFA usecase override diagnostic, not proof this front stream selected it. |
| `Quad CFA usecase selected` (`0x103ea`) | `chi_initialize_override_session` (xref `0x6f56c`) | Identifies a session-initialization diagnostic; no link to the r2 camera-1 session is present. |
| `Jpeg is not required in FeatureQuadcfa` (`0x17f6e`) | `FeatureQuadCFA::RequestThread` (xref `0xadb08`) | Suggests a QCFA request path can omit JPEG work; it does not establish that the observed request used this path. |
| `FeatureQuadCFA: GetImageBuffer failed, No RDI buffer for frameNumber %d` (`0xca08`) | `FeatureQuadCFA::GenerateFullsizeRDIRequest` (xref `0xb5084`) | Names an RDI-buffer failure diagnostic but is not present in the supplied capture logs. |
| `QCFA sensor full size output: %dx%d` (`0x403a2`) | `AdvancedCameraUsecase::Initialize` (xrefs `0x614dc`, `0x61b70`) | Shows QCFA-related full-size configuration logging; it does not show what configuration was active during the failed capture. |

These paths make the missing per-frame CHI/CamX diagnostics more valuable for
separating an ordinary JPEG encode from a remosaic/full-size RDI workflow. They
remain strings and static code associations, not runtime evidence. Static
reference scanning did not resolve the CHI `maxJpegRes` literal to a callsite,
so no conclusion is drawn from that string.

### Front sensor module and override text

The pinned vendor tree also contains
`com.qti.sensormodule.j20c_ofilm_s5k3t2_front.bin` (Git blob
`1fbf07b83b33ef8147bbdc4a3962d56ca20ded6c`, SHA-256
`692b558a5d9b3c77014276df3e1429ac6e253678e381bc082dd60b775265f63e`). Its
serialized descriptor table contains three `streamConfiguration` entries:

| Descriptor ID | Eight serialized 64-bit values (hex) | Fourth/fifth values |
|---:|---|---:|
| 18 | `0x2b, 0, 0, 0x1440, 0xf28, 0xa, 1, 0` | 5184 x 3880 |
| 224 | `0x2b, 0, 0, 0xa20, 0x794, 0xa, 1, 0` | 2592 x 1940 |
| 430 | `0x2b, 0, 0, 0x500, 0x2d0, 0xa, 1, 0` | 1280 x 720 |

The 1569 descriptor records begin at file offset `0xf0`, are 72 bytes each,
and end at `0x1ba38`; the value pool begins there. I read the three entries
whose descriptor name is `streamConfiguration` and recorded their eight u64
values above; the width/height position is identified by the repeated
structure, not by inferring meanings for the other fields. This is stronger
than a raw byte-pattern hit, but it still does not show which stream/mode the
HAL programs for the failed request or prove that an app JPEG path can return
the full-size image. It is consistent with the Camera2 dump's vendor and
standard size entries, not a runtime capture result.

The three mode blocks also end with `capability` descriptors 223, 429, and 635
whose serialized values are respectively `0`, `0`, and `1`. The Qualcomm XSD
lists `SensorCapability` in order `NORMAL`, `HFR`, `IHDR`, `PDAF`, `QUADCFA`,
…; if the serialized enum ordinals follow that schema order, those values
represent NORMAL, NORMAL, HFR, with no QUADCFA capability value (ordinal 4).
CamX source uses a QUADCFA mode capability to set `isQuadCFASensor`, which the
CHI QCFA selector checks. The no-QUADCFA interpretation is conditional on the
serialized value being a direct enum ordinal; that mapping and the exact CamX
revision are not verified. A local cross-check of the rear IMX682 module is a
warning against treating these values as a binary exclusion: its 9248x6944
mode also serializes `RemosaicTypeInfo` as `4` and `capability` as `0`. The
full-resolution front mode's `RemosaicTypeInfo` value `4` is likewise
unresolved. These static values do not establish whether the front QCFA route
is active, and do not identify the missing JPEG's cause.

#### QCFA selector cross-check — source mirror, not exact-build proof

A public Qualcomm CHI-CDK source mirror at commit
[`9a79e3c`](https://github.com/tadiphone-caf/vendor_qcom_proprietary/tree/9a79e3c6b709ced2c53befa46628395989d8892b/chi-cdk/vendor/chioverride/default)
contains the same QCFA diagnostic strings as the pinned CHI blob. Its
`UsecaseSelector::GetMatchingUsecase` selects the QCFA usecase only when the
session has exactly two streams, the sensor mode advertises its QuadCFA flag,
the logical camera type is default, and the JPEG/YUV/HEIF snapshot is larger
than half the QuadCFA mode dimensions. Three additional public CHI-CDK source
copies at [36fc163a](https://github.com/comprehensive9/vendor_qcom_proprietary/blob/36fc163a534963a5b3af52186af5efcc63401ad2/chi-cdk/core/chiusecase/chxusecaseutils.cpp),
[9f17f1b5](https://github.com/Hacker90/CamxChi-SrcCode/blob/9f17f1b568626b393e785b369c5dc94543774d7a/chi-cdk/core/chiusecase/chxusecaseutils.cpp),
and [6d0bfb84](https://github.com/MDNSSKNGHT/CAMX_SAIPAN_LA.UM.8.13.R1/blob/6d0bfb84243a5edc6f4340ce9f103dcc56862b7c/chi-cdk/core/chiusecase/chxusecaseutils.cpp)
show the same two-stream gate, but their diagnostic source lines also differ
from the pinned binary. This is cross-source consistency, not proof of the
exact compiled implementation. In that source, the selected QuadCFA usecase
uses the feature-based implementation only when
`UseFeatureForQuadCFA()` is enabled; in that implementation, the single-frame
snapshot path starts a full-size RDI session, requests an RDI buffer, then
processes the snapshot. Otherwise the source selects a separate legacy
`UsecaseQuadCFA` implementation.

The r2 app's `singleStill=true` path omits preview when creating the session;
its log says `configure id=1 target=5184x3880 preview=false`, and the app source
builds the outputs list with only the ImageReader surface. Thus the tested
session had one application output stream. **If** the public source mirror's
selector logic matches this vendor build, that one-stream session would not
satisfy the exact-two-stream QCFA selection predicate; QCFA RDI error strings
would then be a poor explanation for this particular run. The mirror's exact
revision is not established as identical to the pinned blob, the binary's
active sensor-mode QuadCFA flag is not present in the captured logs, and no
usecase-selection diagnostic appears in the submitted traces. Treat this as a
coverage/route hypothesis—not a root cause, fix recommendation, or reason to
repeat the device trial.

I also disassembled the pinned binary's `chi_initialize_override_session`
(`0x6e168`, 9664 bytes). The QCFA-selection string reference is at `0x6f56c`.
The saved pointer at this point is the `operation_mode` field of the
`camera3_stream_configuration`; this block is preceded by comparisons against
vendor operation-mode values `0x8007`, `0x80f5`, and `0x80f3`. The logger call
passes line value `0x272` (626); the public mirror has the same diagnostic at
line 567, further evidence that the mirror is not line-identical to the
compiled source.

A nearby `cmp w15, #2` / `b.ne` branch occurs at `0x6f598`, but `w15` is loaded
with `num_streams` at `0x6f440` and is overwritten by `mvn w15, w0` at
`0x6f530` on the special-operation-mode path. Thus that comparison means
`num_streams == 2` only on paths that bypass the overwrite; it is not a
universal two-stream QCFA guard. The QCFA log reference precedes this branch,
and I have not established that the branch guards that QCFA selection or
resolved all remaining register provenance. The exact binary therefore does
**not** yet confirm the public mirror's selector predicate for this build. The
one-stream r2 session remains a plausible test-route limitation, not a
binary-proven exclusion of QCFA.

The adjacent `camxoverridesettings.txt` contains the text
`#exposeFullSizeForQCFA=FALSE` and `#useFeatureForQCFA=1`; both lines are
commented out. They cannot be read as active values, and the file alone does
not show effective runtime overrides or explain the capture failure.

## Correlation with submitted captures

The available r2 live excerpt records front camera 1 configured at
`5184x3880`, `capture_started` at 19:21:29.309 and `capture_completed` at
19:21:29.399, but no `image_received` callback before Camera3 begins
`disconnectImpl` at 19:21:35.622. The app's test code schedules a 12-second
capture timeout, while its `close()` path removes that timeout; the trace has
no timeout message and the early disconnect's trigger is not identified. Thus
the excerpt establishes that no JPEG callback is logged during the recorded
open interval, not that a full 12-second wait elapsed. The result callback is
separate from the ImageReader callback and is not evidence that the JPEG BLOB
arrived.

The excerpt also does **not** include the CamX per-frame JPEG-node messages, a
Camera3 output-buffer status, or a HAL error notification that would distinguish
negotiation, encode, aggregation, or result delivery. A search of the submitted
text captures found no matching literal JPEG-node failure line associated with
that r2 frame. This sparse evidence cannot rule out an internal failure or
explain the early teardown.

I also checked two similarly worded CamX errors from the separate Aperture
log against the exact pinned `camera.qcom.so` strings and AArch64 callsites.
The `JPEGAggr_EPR m_bAuxAggr is FALSE` log's callsite at `0x38d250` continues
into subsequent processing code; it does not immediately return an error.
The JPEG encoder's `Aspect ratio for thumbanil is not matched` callsite at
`0x39d284` likewise continues into dimension-selection code. These are not
proof that either pipeline completed successfully, and those log records are
not tied to the r2 front 20 MP frame. They do mean the words `ERROR` or `FALSE`
alone are insufficient grounds to patch the aggregator or thumbnail path.

The later three freezes after the front buffer enlargement remain user-reported
outcomes; their detailed diagnostic logs are not present in this workspace.
The buffer exception is withdrawn and must not be retried.

## Engineering conclusion

Current evidence localizes the *next diagnostic boundary*, not a proven defect:
trace the same failed frame through (1) CamX JPEG-node buffer negotiation,
(2) JPEG encoder execution and aggregation, and (3) HAL-to-framework output
buffer return. No safe source-level fix follows from strings or local symbols
alone. Keep the HAL-reported `android.jpeg.maxSize` clamp and ordinary front
JPEG path unchanged until the already-recorded failed-run diagnostics show
which of these stages failed. Do not repeat the 20 MP device trial to obtain
that evidence.

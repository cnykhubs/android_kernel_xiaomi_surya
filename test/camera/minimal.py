#!/usr/bin/env python3
"""Select platform inputs for a native-only cameraserver build on hosted Linux."""
import sys
from pathlib import Path

# Include platform makefiles, native libraries, interfaces, APEX and Go plugins.
# Leave out CTS, non-Linux tools, unrelated devices, emulator and app trees.
TREES = '''build system bootable hardware trusty external/trusty device/generic/goldfish device/generic/goldfish-opengl device/generic/trusty
device/google/cuttlefish_prebuilts device/google/cuttlefish device/generic/common device/qcom device/lineage device/xiaomi vendor
frameworks/wilhelm frameworks/rs development
frameworks/av frameworks/native frameworks/base frameworks/hardware frameworks/libs
frameworks/proto_logging frameworks/minikin frameworks/opt/telephony frameworks/opt/net packages/modules
test/app_compat/csuite test/suite_harness platform_testing test/vts test/vts-testcase/hal test/mts
tools/tradefederation tools/asuite sdk frameworks/ex packages/services
packages/providers/MediaProvider packages/services/Car packages/apps/DocumentsUI
bionic art libcore libnativehelper dalvik lineage-sdk kernel/configs kernel/prebuilts toolchain/pgo-profiles device/common
kernel/xiaomi/surya tools/metalava tools/treble tools/extract-utils
prebuilts/build-tools prebuilts/clang/host/linux-x86 prebuilts/go/linux-x86
prebuilts/jdk/jdk21 prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8
prebuilts/kernel-build-tools prebuilts/clang/kernel/linux-x86 prebuilts/misc
prebuilts/tools-lineage prebuilts/bazel/common prebuilts/rust prebuilts/runtime
prebuilts/module_sdk prebuilts/clang-tools prebuilts/r8 prebuilts/tools
prebuilts/bundletool prebuilts/manifest-merger prebuilts/sdk prebuilts/ndk tools/platform-compat tools/tradefederation/core
'''.split()
NATIVE = '''spdx-tools conscrypt libcap-ng libfuse liblc3 libldac libnl libprotobuf-mutator
liburing libusb libutf libva tinyxml tinyalsa_new shaderc angle mesa3d minigbm
edid-decode libdrm libepoxy llvm clang webrtc sonivox parameter-framework pffft
libconfig libncurses fastrpc fft2d jsmn json-c pigweed capstone open-dice libtraceevent
libtracefs libxkbcommon wuffs-mirror-release-c vulkan-validation-layers googleapis
libtextclassifier libwebsockets libpcap squashfs-tools puffin libchrome-gestures wpa_supplicant_8 emboss
okhttp apache-harmony apache-http error_prone libphonenumber tagsoup rappor
google-breakpad bouncycastle sqlite javapoet dagger2 guava gson junit mockito
bazelbuild-rules_license bazelbuild-rules_python bazelbuild-rules_rust
XNNPACK FXdiv FP16 pthreadpool gemmlowp ruy tensorflow
aac abseil-cpp arm-optimized-routines avb bazel-skylib bazelbuild-rules_cc bazelbuild-rules_go bazelbuild-platforms
bc boringssl brotli bsdiff bzip2 cblas compiler-rt cpu_features cpuinfo curl dlmalloc
dng_sdk double-conversion dtc dynamic_depth e2fsprogs eigen elfutils erofs-utils expat
f2fs-tools fdlibm fec flac flatbuffers fmtlib freetype fsverity-utils gflags giflib
go-cmp golang-protobuf google-benchmark googletest grpc-grpc gwp_asan harfbuzz_ng
icu image_io jemalloc_new jsoncpp kernel-headers libaom libavc libbpf libbrillo libcap
libchrome libcxx libcxxabi libdav1d libdivsufsort libdrm libevent libexif libffi libgav1
libgsm libhevc libjpeg-turbo libmpeg2 libogg libopus libpng libultrahdr libvpx libwebm
libxaac libxml2 libyuv licenseclassifier llvm-libc lz4 lzma mdnsresponder minijail mksh
modp_b64 musl nanopb-c neon_2_sse one-true-awk openscreen pcre perfetto piex protobuf
python regex-re2 rust scrypt scudo selinux skia sonic speex tinycompress sqlite starlark-go stg
swiftshader tinyalsa tinyxml2 toybox tremolo vixl vulkan-headers webp xmp_toolkit
xz-embedded zlib zstd'''.split()


def selected(projects):
    roots = set(TREES) | {'external/' + name for name in NATIVE}
    return sorted(path for path in projects if any(str(p) in roots for p in [Path(path), *Path(path).parents]))


if __name__ == '__main__':
    print(*selected(Path(sys.argv[1]).read_text().splitlines()), sep='\n')

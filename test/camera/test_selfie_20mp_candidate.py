#!/usr/bin/env python3
"""Host checks for the narrowly gated, vendor-listed front 20 MP experiment.

These tests exercise patch scope and the exact stream predicate only. They do
not build CameraService, configure the proprietary HAL, or validate a capture.
"""
import hashlib
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from verify import FILES

HERE = Path(__file__).resolve().parent
BASE = Path("services/camera/libcameraservice")
PATCH = HERE / "experimental-surya-selfie-jpeg.diff"


class Selfie20MpCandidateTest(unittest.TestCase):
    def test_patch_applies_and_is_exactly_scoped(self):
        source = Path(os.environ.get("SURYA_AV_SOURCE", "/tmp/avsrc"))
        if not (source / BASE / "utils/SessionConfigurationUtils.cpp").is_file():
            self.skipTest("set SURYA_AV_SOURCE to the pinned frameworks/av checkout")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in (
                "api2/CameraDeviceClient.cpp",
                "utils/SessionConfigurationUtils.cpp",
                "utils/SessionConfigurationUtils.h",
            ):
                path = BASE / name
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                data = (source / path).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), FILES[name])
                (root / path).write_bytes(data)
            subprocess.run(
                ["git", "apply", str(HERE / "experimental-surya-jpeg.diff")],
                cwd=root,
                check=True,
            )
            subprocess.run(["git", "apply", str(PATCH)], cwd=root, check=True)
            client = (root / BASE / "api2/CameraDeviceClient.cpp").read_text()
            utils = (root / BASE / "utils/SessionConfigurationUtils.cpp").read_text()
            match = re.search(
                r"/\*suryaTestJpeg\*/ (.*?\n\s*\"df90a68016\")\);", client, re.S
            )
            self.assertIsNotNone(match)
            condition = match.group(1)
            predicate_match = re.search(r"const bool suryaFullJpeg = (.*?);", utils, re.S)
            self.assertIsNotNone(predicate_match)
            predicate = predicate_match.group(1)
            self.assertIn("!respectSurfaceSize && !suryaFullJpeg &&", utils)
            self.assertIn("exact vendor-listed full-size JPEG", utils)

            cpp = r'''
#include <cassert>
#include <string>
using namespace std;
namespace android::base {
string device = "surya", version = "df90a68016";
string GetProperty(const string& key, const string&) {
    return key == "ro.product.device" ? device : version;
}
}
constexpr int HAL_PIXEL_FORMAT_BLOB=33, HAL_DATASPACE_V0_JFIF=7;
string packageName="id.surya.aperture.test2";
string getPackageName() { return packageName; }
string mCameraIdStr="1", physicalCameraId="";
string logicalCameraId="1";
bool mPrivilegedClient=false;
bool client() { return @CLIENT@; }
bool jpeg(bool suryaTestJpeg, int format, int dataSpace, int width, int height) {
  return @PREDICATE@;
}
int main() {
 assert(client());
 packageName="org.lineageos.aperture"; assert(!client()); packageName="id.surya.aperture.test2";
 mCameraIdStr="0"; assert(client()); mCameraIdStr="21"; assert(!client()); mCameraIdStr="1";
 physicalCameraId="1"; assert(!client()); physicalCameraId="";
 mPrivilegedClient=true; assert(!client()); mPrivilegedClient=false;
 android::base::device="other"; assert(!client()); android::base::device="surya";
 android::base::version="other"; assert(!client()); android::base::version="df90a68016";
 assert(jpeg(true,33,7,5184,3880));
 assert(!jpeg(false,33,7,5184,3880)); assert(!jpeg(true,32,7,5184,3880));
 assert(!jpeg(true,33,8,5184,3880)); assert(!jpeg(true,33,7,2592,1940));
 assert(!jpeg(true,33,7,5184,3879)); assert(!jpeg(true,33,7,5183,3880));
 logicalCameraId="0"; assert(jpeg(true,33,7,9248,6944));
 assert(!jpeg(true,33,7,5184,3880));
 logicalCameraId="21"; assert(!jpeg(true,33,7,5184,3880));
}
'''.replace("@CLIENT@", condition).replace("@PREDICATE@", predicate)
            (root / "test.cpp").write_text(cpp)
            subprocess.run(
                ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "test.cpp", "-o", "test"],
                cwd=root,
                check=True,
            )
            subprocess.run([str(root / "test")], cwd=root, check=True)

    def test_aperture_patch_files_are_well_formed(self):
        for patch in (HERE.parent.parent / "Aperture-Surya-T2.patch", HERE / "aperture-handoff.diff"):
            subprocess.run(["git", "apply", "--numstat", str(patch)], check=True,
                           stdout=subprocess.PIPE, text=True)

    def test_aperture_test_option_uses_vendor_full_size_only(self):
        patch = (HERE / "aperture-handoff.diff").read_text()
        self.assertIn("versionCode = 10", patch)
        self.assertIn('id.equals("1") && full!=null && full.getWidth()==5184 && full.getHeight()==3880', patch)
        self.assertIn("Uji selfie vendor 20 MP", patch)
        self.assertIn("frontFullSizeTrial()", patch)
        self.assertIn("outputs.add(preview.getHolder().getSurface())", patch)
        self.assertIn("preview=true twoStreamTrial=", patch)
        self.assertIn("jpegOnlyTarget=true", patch)
        self.assertIn("pratinjau aktif", patch)
        self.assertNotIn("pratinjau dijeda", patch)
        self.assertIn("capture_failed reason=", patch)
        build_script = (HERE / "build-platform.sh").read_text()
        patch_list = re.search(r"^patches=\((.*)\)$", build_script, re.M)
        self.assertIsNotNone(patch_list)
        self.assertNotIn("experimental-jpeg-buffer.diff", patch_list.group(1))
        self.assertIn("guard-raw.diff", patch_list.group(1))
        self.assertIn("HAL-reported JPEG clamp", build_script)
        self.assertIn("Timeout HAL • start=", patch)
        base_patch = (HERE.parent.parent / "Aperture-Surya-T2.patch").read_text()
        self.assertIn("b.addTarget(still?reader.getSurface():preview.getHolder().getSurface())", base_patch)
        self.assertIn("experimental-surya-selfie-jpeg.diff", (HERE / "SELFIE_20MP_TEST.md").read_text())


if __name__ == "__main__":
    unittest.main()

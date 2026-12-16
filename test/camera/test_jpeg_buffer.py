#!/usr/bin/env python3
"""Host-only regression: rear-only buffer trial, with front JPEG clamp retained."""
import hashlib
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path('services/camera/libcameraservice')
PINS = {
    'api2/CameraDeviceClient.cpp': '8d27bdd1751138f942c56cdcc1ae2306006d766566f637e70f9edd1f5dbbc416',
    'common/CameraDeviceBase.h': 'b87fa58719fbc60901600106f8b129580fe9ab07d1a23aa8f6cbf1ee2072681b',
    'device3/Camera3Device.cpp': 'a130962cba742bf339a30f50708063efd83853a4cae4b5d2390a11be69fb53ad',
}

class JpegBuffer(unittest.TestCase):
    def test_bounded_client_and_buffer(self):
        source = Path(os.environ.get('SURYA_AV_SOURCE', '/tmp/avsrc'))
        if not (source / BASE / 'common/CameraDeviceBase.h').is_file():
            self.skipTest('set SURYA_AV_SOURCE to the full pinned frameworks/av')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, digest in PINS.items():
                path = BASE / name
                data = (source / path).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(data)
            subprocess.run(['git', 'apply', str(HERE / 'experimental-jpeg-buffer.diff')], cwd=root, check=True)
            client = (root / BASE / 'api2/CameraDeviceClient.cpp').read_text()
            device = (root / BASE / 'device3/Camera3Device.cpp').read_text()
            client_expr = re.search(r'setSuryaJpegBufferTrial\((.*?)\);', client, re.S).group(1)
            trial_expr = re.search(r'    const bool suryaRearBufferTrial = .*?    const bool suryaBufferTrial = .*?;', device, re.S).group(0)
            self.assertIn('!mPrivilegedClient && !suryaBufferTrial && jpegBufferSize > maxJpegBufferSize', device)
            self.assertNotIn('suryaFrontBufferTrial', device)
            self.assertIn('front 5184x3880 buffer enlargement was withdrawn', device)
            code = r'''
#include <cassert>
#include <string>
#include <sys/types.h>
using namespace std;
namespace android::base {
string device="surya", version="df90a68016";
string GetProperty(const string& key, const string&) { return key == "ro.product.device" ? device : version; }
}
string packageName="id.surya.aperture.test2", mCameraIdStr="0", mId="0";
string getPackageName() { return packageName; }
bool mPrivilegedClient=false, mSuryaJpegBufferTrial=true;
struct Size { int width, height; } maxDefaultJpegResolution{4624,3472};
constexpr ssize_t kSuryaRearTrialBufferCeiling=192*1024*1024;
bool client() { return @CLIENT@; }
ssize_t buffer(unsigned width, unsigned height, bool useMaxSensorPixelModeThreshold,
               ssize_t maxJpegBufferSize, ssize_t jpegBufferSize) {
@TRIAL@
  if (!mPrivilegedClient && !suryaBufferTrial && jpegBufferSize > maxJpegBufferSize)
      jpegBufferSize=maxJpegBufferSize;
  return jpegBufferSize;
}
int main() {
  assert(client()); packageName="org.lineageos.aperture"; assert(!client()); packageName="id.surya.aperture.test2";
  mCameraIdStr="1"; assert(!client()); mCameraIdStr="21"; assert(!client()); mCameraIdStr="0";
  android::base::device="other"; assert(!client()); android::base::device="surya";
  android::base::version="other"; assert(!client()); android::base::version="df90a68016";
  mPrivilegedClient=true; assert(!client()); mPrivilegedClient=false;
  ssize_t max=48163592, calc=191867904;
  assert(buffer(9248,6944,false,max,calc)==calc);
  mSuryaJpegBufferTrial=false; assert(buffer(9248,6944,false,max,calc)==max); mSuryaJpegBufferTrial=true;
  mId="1"; assert(buffer(9248,6944,false,max,calc)==max); mId="0";
  assert(buffer(9247,6944,false,max,calc)==max); assert(buffer(9248,6943,false,max,calc)==max);
  assert(buffer(9248,6944,true,max,calc)==max);
  maxDefaultJpegResolution.width=4600; assert(buffer(9248,6944,false,max,calc)==max);
  maxDefaultJpegResolution.width=4624; maxDefaultJpegResolution.height=3400;
  assert(buffer(9248,6944,false,max,calc)==max); maxDefaultJpegResolution.height=3472;
  assert(buffer(9248,6944,false,max-1,calc)==max-1);
  assert(buffer(9248,6944,false,max,kSuryaRearTrialBufferCeiling+1)==max);
  assert(buffer(9248,6944,false,max,100)==100);
  // Camera 1's 20 MP path must retain the framework clamp after three reported freezes.
  mId="1"; maxDefaultJpegResolution={2592,1940};
  max=15085448; calc=59555336;
  assert(buffer(5184,3880,false,max,calc)==max);
  mSuryaJpegBufferTrial=false; assert(buffer(5184,3880,false,max,calc)==max); mSuryaJpegBufferTrial=true;
  mId="0"; assert(buffer(5184,3880,false,max,calc)==max); mId="1";
  assert(buffer(5183,3880,false,max,calc)==max); assert(buffer(5184,3879,false,max,calc)==max);
  assert(buffer(5184,3880,true,max,calc)==max);
  maxDefaultJpegResolution.width=2580; assert(buffer(5184,3880,false,max,calc)==max);
  maxDefaultJpegResolution.width=2592; maxDefaultJpegResolution.height=1930;
  assert(buffer(5184,3880,false,max,calc)==max); maxDefaultJpegResolution.height=1940;
  assert(buffer(5184,3880,false,max-1,calc)==max-1);
  assert(buffer(5184,3880,false,max,100)==100);
  mPrivilegedClient=true; assert(buffer(5184,3880,false,max,calc)==calc);
  max=48163592; calc=191867904; maxDefaultJpegResolution={4624,3472};
  mId="0";
  // The measured requested size is consistent with the stock fourfold area scaling.
  constexpr ssize_t minJpeg=262152;
  float ratio=float(9248*6944)/float(4624*3472);
  ssize_t computed=ratio*(max-minJpeg)+minJpeg;
  assert(computed==191867904);
}
'''.replace('@CLIENT@', client_expr).replace('@TRIAL@', trial_expr)
            (root / 'test.cpp').write_text(code)
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                            '-fsanitize=undefined', 'test.cpp', '-o', 'test'], cwd=root, check=True)
            subprocess.run([str(root / 'test')], cwd=root, check=True)

if __name__ == '__main__':
    unittest.main()

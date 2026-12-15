#!/usr/bin/env python3
"""Host-only checks for a *not flashable* Surya JPEG experiment."""
import hashlib
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from verify import FILES

HERE = Path(__file__).resolve().parent
BASE = Path('services/camera/libcameraservice')


class ExperimentalJpeg(unittest.TestCase):
    def test_scope_and_original_rounding(self):
        source = Path(os.environ.get('SURYA_AV_SOURCE', '/tmp/avsrc'))
        if not (source / BASE / 'utils/SessionConfigurationUtils.cpp').is_file():
            self.skipTest('set SURYA_AV_SOURCE to pinned frameworks/av')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('api2/CameraDeviceClient.cpp', 'utils/SessionConfigurationUtils.cpp',
                         'utils/SessionConfigurationUtils.h'):
                path = BASE / name
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                data = (source / path).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), FILES[name])
                (root / path).write_bytes(data)
            subprocess.run(['git', 'apply', str(HERE / 'experimental-surya-jpeg.diff')],
                           cwd=root, check=True)
            client = (root / BASE / 'api2/CameraDeviceClient.cpp').read_text()
            utils = (root / BASE / 'utils/SessionConfigurationUtils.cpp').read_text()
            match = re.search(r'/\*suryaTestJpeg\*/ (.*?\n\s*"df90a68016")\);', client, re.S)
            self.assertIsNotNone(match)
            condition = match.group(1)
            predicate = re.search(r'const bool suryaFullJpeg = (.*?);', utils, re.S).group(1)
            self.assertIn('!respectSurfaceSize && !suryaFullJpeg &&', utils)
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
string mCameraIdStr="0", physicalCameraId="";
bool mPrivilegedClient=false;
bool client() { return @CLIENT@; }
bool jpeg(bool suryaTestJpeg, int format, int dataSpace, int width, int height) {
  return @PREDICATE@;
}
int main() {
 assert(client());
 packageName="org.lineageos.aperture"; assert(!client()); packageName="id.surya.aperture.test2";
 mCameraIdStr="1"; assert(!client()); mCameraIdStr="0";
 physicalCameraId="0"; assert(!client()); physicalCameraId="";
 mPrivilegedClient=true; assert(!client()); mPrivilegedClient=false;
 android::base::device="other"; assert(!client()); android::base::device="surya";
 android::base::version="other"; assert(!client()); android::base::version="df90a68016";
 assert(jpeg(true,33,7,9248,6944));
 assert(!jpeg(false,33,7,9248,6944)); assert(!jpeg(true,32,7,9248,6944));
 assert(!jpeg(true,33,8,9248,6944)); assert(!jpeg(true,33,7,4624,3472));
 assert(!jpeg(true,33,7,9248,6943)); assert(!jpeg(true,33,7,9247,6944));
}
'''.replace('@CLIENT@', condition).replace('@PREDICATE@', predicate)
            (root / 'test.cpp').write_text(cpp)
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                            '-fsanitize=undefined', 'test.cpp', '-o', 'test'], cwd=root, check=True)
            subprocess.run([str(root / 'test')], cwd=root, check=True)


if __name__ == '__main__':
    unittest.main()

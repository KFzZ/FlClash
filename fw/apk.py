"""Verify the signed FW APK before upload."""
import io
import os
import re
import subprocess
import zipfile
from pathlib import Path

from PIL import Image

from network import ASSET, verify
from patch import check

TMP = Path(os.environ['RUNNER_TEMP'])
FW = TMP / 'FW-arm64.apk'
ABI = 'lib/arm64-v8a/'
FLUTTER = 'assets/flutter_assets/'
DATA = FLUTTER + 'assets/data/'
SO = ['libconcord.so', 'libconcord_tsnet.so', 'libcore_jni.so', 'libflutter.so', 'libapp.so']


def run(*args):
    return subprocess.check_output([str(a) for a in args], text=True, stderr=subprocess.STDOUT)


def verify_signature(path):
    run('zipalign', '-c', '-P', '16', '4', path)
    text = run('apksigner', 'verify', '--verbose', path)
    schemes = re.findall(r'Verified using (v[\d.]+) scheme[^\n]*: true', text)
    check('v2' in schemes or 'v3' in schemes, 'Missing modern Android signature: ' + path.name)
    return schemes


def pixels(blob):
    with Image.open(io.BytesIO(blob)) as im:
        # Ignore RGB under fully transparent pixels, preserving alpha and all visible colors.
        rgba = im.convert('RGBA')
        rgba.paste((0, 0, 0, 0), mask=rgba.getchannel('A').point(lambda a: 255 if a == 0 else 0))
        return im.size, rgba.tobytes()


def verify_package(path):
    sigs = verify_signature(path)
    certs = run('apksigner', 'verify', '--print-certs', path)
    digest = re.search(r'certificate SHA-256 digest: ([a-fA-F0-9]{64})', certs)
    check(digest, 'Missing FW signing certificate digest')
    print('FW signing certificate SHA-256:', digest[1])
    badging = run('aapt', 'dump', 'badging', path)
    package = 'com.fw.proxy'
    version = '91'
    first = badging.splitlines()[0]
    check(f"name='{package}'" in first and f"versionName='{version}'" in first, 'Wrong package or release: ' + first)
    check("application-debuggable" not in badging, 'Debug build rejected')
    check("versionCode='78'" in first and "application-label:'FW'" in badging, 'Invalid versionCode or app label')
    check("launchable-activity:" in badging and "icon='" in badging, 'No launcher or icon')
    xml = run('aapt', 'dump', 'xmltree', path, 'AndroidManifest.xml')
    check('com.fw.proxy.files' in xml and 'com.follow.clash.permission.RECEIVE_BROADCASTS' not in xml,
          'Provider or custom permission conflicts with FlClash')
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        check(len(names) == len(set(names)) and z.testzip() is None, 'Duplicate ZIP names or CRC failure')
        libs = [n for n in names if n.startswith('lib/') and n.endswith('.so')]
        check({n.split('/')[1] for n in libs} == {'arm64-v8a'}, 'ABI mismatch')
        for lib in SO:
            check(ABI + lib in libs, 'Missing ' + lib)
        for name in libs:
            with z.open(name) as f:
                header = f.read(20)
            check(header[:6] == b'\x7fELF\x02\x01' and header[18:20] == b'\xb7\x00', 'Not aarch64 ELF: ' + name)
        for name in ['GEOIP.metadb', 'GEOSITE.dat']:
            check(z.read(DATA + name) == (ASSET.parent / name).read_bytes(), 'Geo asset differs from tag: ' + name)
        check(ABI + 'libbarhopper_v3.so' not in libs, 'Removed scanner is still bundled')
        content = z.read(DATA + 'fw.yaml')
        check(content == ASSET.read_bytes(), 'FW asset differs from verified input')
        try:
            verify(content)
        except Exception:
            raise SystemExit('Invalid APK FW profile; values withheld') from None
        check(z.read(FLUTTER + 'assets/images/icon.png') == Path('assets/images/icon.png').read_bytes(), 'Wrong Flutter logo')
        expected = [pixels(Path('android/app/src/main/res', p).read_bytes()) for p in
                    ('mipmap-xhdpi/ic_launcher.webp', 'drawable-xxxhdpi/ic_launcher_art.png')]
        for n in names:
            if n.startswith('res/') and n.lower().endswith(('.png', '.webp')) and not n.endswith('.9.png'):
                try:
                    raster = pixels(z.read(n))
                except OSError:
                    continue
                if raster in expected:
                    expected.remove(raster)
        check(not expected, f'Missing FW icon pixels; unmatched dimensions: {[size for size, _ in expected]}')
    print(path.name, first, sigs, 'arm64-v8a, Concord/JNI, geo data, signature, alignment OK')
    return sigs


if __name__ == '__main__':
    verify_package(FW)

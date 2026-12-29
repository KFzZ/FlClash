"""Fail closed on the signed output, then measure raw and paired control copies."""
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

from network import ASSET, verify
from patch import check

TMP = Path(os.environ['RUNNER_TEMP'])
LOCK = json.loads((TMP / 'release.json').read_text())
FW = TMP / 'FW-arm64.apk'
REF = TMP / 'official.apk'
ABI = 'lib/arm64-v8a/'
FLUTTER = 'assets/flutter_assets/'
DATA = FLUTTER + 'assets/data/'
SIG = re.compile(r'META-INF/(?:[^/]+\.(?:SF|RSA|DSA|EC)|MANIFEST.MF)$', re.I)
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


def verify_package(path, official=False):
    sigs = verify_signature(path)
    if not official:
        certs = run('apksigner', 'verify', '--print-certs', path)
        digest = re.search(r'certificate SHA-256 digest: ([a-fA-F0-9]{64})', certs)
        check(digest, 'Missing FW signing certificate digest')
        print('FW signing certificate SHA-256:', digest[1])
    badging = run('aapt', 'dump', 'badging', path)
    package = 'com.follow.clash' if official else 'com.fw.proxy'
    version = LOCK['tag'][1:] if official else '91'
    first = badging.splitlines()[0]
    check(f"name='{package}'" in first and f"versionName='{version}'" in first, 'Wrong package or release: ' + first)
    check("application-debuggable" not in badging, 'Debug build rejected')
    if not official:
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
        if not official:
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


def normalized(src, stem, keystore, env):
    # Measurement only. Never distribute, or sign a third-party binary with the FW key.
    raw, aligned, signed = [TMP / (stem + suffix + '.apk') for suffix in ('-raw', '-aligned', '-control')]
    with zipfile.ZipFile(src) as old, zipfile.ZipFile(raw, 'w') as out:
        for name in sorted(old.namelist()):
            if name.endswith('/') or SIG.fullmatch(name):
                continue
            mode = zipfile.ZIP_STORED if name == 'resources.arsc' else zipfile.ZIP_DEFLATED
            out.writestr(zipfile.ZipInfo(name), old.read(name), compress_type=mode, compresslevel=9)
    run('zipalign', '-f', '-P', '16', '4', raw, aligned)
    subprocess.run(['apksigner', 'sign', '--ks', str(keystore), '--ks-pass', 'env:PAIR_PASS',
                    '--v1-signing-enabled', 'false', '--v2-signing-enabled', 'true', '--v3-signing-enabled', 'true',
                    '--v4-signing-enabled', 'false', '--min-sdk-version', '24', '--out', str(signed), str(aligned)],
                   env=env, check=True)
    run('zipalign', '-c', '-P', '16', '4', signed)
    run('apksigner', 'verify', '--min-sdk-version', '24', signed)
    return signed


def compare(a, b, label):
    official, fw = a.stat().st_size, b.stat().st_size
    delta = fw - official
    return {'official': official, 'fw': fw, 'delta': delta, 'pct': f'{100 * delta / official:+.6f}%'}


def measure(attempt):
    ref_sigs = verify_package(REF, True)
    fw_sigs = verify_signature(FW)
    raw = compare(REF, FW, 'original-' + attempt)
    with zipfile.ZipFile(REF) as left, zipfile.ZipFile(FW) as right:
        for name in [ABI + n for n in SO] + [DATA + 'GEOIP.metadb', DATA + 'GEOSITE.dat', 'resources.arsc']:
            check(left.getinfo(name).compress_type == right.getinfo(name).compress_type, 'Different ZIP policy: ' + name)
    check(ref_sigs == fw_sigs, f'Signing schemes differ: {ref_sigs} vs {fw_sigs}')
    key = TMP / 'control.p12'
    key.unlink(missing_ok=True)
    env = dict(os.environ, PAIR_PASS=os.urandom(20).hex())
    subprocess.run(['keytool', '-genkeypair', '-keystore', str(key), '-storetype', 'PKCS12', '-alias', 'control',
                    '-storepass:env', 'PAIR_PASS', '-keyalg', 'RSA', '-keysize', '2048', '-validity', '1',
                    '-dname', 'CN=Measurement Only', '-noprompt'], env=env, check=True)
    try:
        same = compare(normalized(REF, 'ref', key, env), normalized(FW, 'fw', key, env), 'paired-' + attempt)
    finally:
        key.unlink(missing_ok=True)
    passed = raw['delta'] <= 0 and same['delta'] <= 0
    data = {**raw, 'control': same['delta'], 'passed': str(passed).lower(),
            'apk_sha256': hashlib.sha256(FW.read_bytes()).hexdigest()}
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        for k, v in data.items():
            print(f'{k}={v}', file=out)
    if not passed:
        print('::warning::Oversize; Upload blocked.')


if __name__ == '__main__':
    try:
        if sys.argv[1] == 'verify':
            verify_package(FW)
        else:
            measure(sys.argv[1])
    except subprocess.CalledProcessError as e:
        raise SystemExit(f'{e.cmd[0]} failed (exit {e.returncode}): {str(e.output)[:500]}') from None

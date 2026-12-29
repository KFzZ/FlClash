"""Fail closed on the signed output, then measure raw and paired control copies."""
import csv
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
from collections import Counter
from pathlib import Path

from PIL import Image

from network import ASSET, verify
from patch import check

TMP = Path(os.environ['RUNNER_TEMP'])
REPORT = TMP / 'report'
LOCK = json.loads((REPORT / 'source.json').read_text())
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
        (REPORT / 'certificate.txt').write_text(digest[1] + '\n')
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


def kind(name):
    if SIG.fullmatch(name):
        return 'v1 signatures'
    if name.startswith(ABI) and name.endswith('.so'):
        return name
    if re.fullmatch(r'classes\d*\.dex', name):
        return 'DEX'
    if name.startswith(FLUTTER):
        base = name.split('/')[-1].lower()
        for part in ('geoip', 'geosite', 'asn'):
            if part in base and base.endswith(('.db', '.mmdb', '.metadb', '.dat', '.mrs', '.bin')):
                return part.upper()
        return 'Flutter assets (excluding GEO/ASN)'
    if name.startswith('res/') or name in ('resources.arsc', 'AndroidManifest.xml'):
        return 'Android resources'
    return 'Other entries'


def inventory(path):
    groups = Counter({'ASN': 0, 'GEOIP': 0, 'GEOSITE': 0, 'v1 signatures': 0})
    files = {}
    align = block = 0
    with path.open('rb') as f, zipfile.ZipFile(path) as z:
        f.seek(z.start_dir - 24)
        tail = f.read(24)
        if tail[8:] == b'APK Sig Block 42':
            block = struct.unpack('<Q', tail[:8])[0] + 8
            f.seek(z.start_dir - block)
            check(f.read(8) == tail[:8], 'APK signing block size mismatch')
        for e in z.infolist():
            groups[kind(e.filename)] += e.compress_size
            files[e.filename] = (e.compress_size, e.file_size, e.compress_type)
            f.seek(e.header_offset + 26)
            length, extra = struct.unpack('<HH', f.read(4))
            f.seek(length, 1)
            buf = f.read(extra)
            while buf:
                if not any(buf):
                    align += len(buf)
                    break
                if len(buf) < 4:
                    break
                tag, count = struct.unpack('<HH', buf[:4])
                if tag == 0xd935:
                    align += count + 4
                buf = buf[4 + count:]
    groups['APK signing block (incl. block padding)'] = block
    groups['ZIP alignment extra / zero padding'] = align
    total = path.stat().st_size
    groups['ZIP headers, directory, descriptors and other overhead'] = total - sum(groups.values())
    check(min(groups.values()) >= 0 and sum(groups.values()) == total, 'Bad ZIP accounting')
    groups['TOTAL'] = total
    return groups, files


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
    x, xf = inventory(a)
    y, yf = inventory(b)
    rows = []
    for name in sorted(xf.keys() | yf.keys()):
        left = xf.get(name, (0, 0, '-'))
        right = yf.get(name, (0, 0, '-'))
        rows.append([name, left[0], right[0], right[0] - left[0], left[1], right[1], left[2], right[2]])
    rows.sort(key=lambda row: -row[3])
    with (REPORT / (label + '.csv')).open('w', newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['file', 'official', 'fw', 'delta', 'raw_official', 'raw_fw', 'method_official', 'method_fw'])
        writer.writerows(rows)
    delta = y['TOTAL'] - x['TOTAL']
    percent = f"{100 * delta / x['TOTAL']:+.6f}%"
    report = [f'### {label} ({percent})', '|ZIP bytes|Official|FW|FW − Official|', '|---|---:|---:|---:|']
    for key in sorted((x.keys() | y.keys()) - {'TOTAL'}) + ['TOTAL']:
        report.append(f'|{key}|{x[key]}|{y[key]}|{y[key] - x[key]:+d}|')
    for title, items in [('Largest increases', rows), ('Largest savings', reversed(rows))]:
        report.append('\n' + title + ':')
        chosen = [item for item in items if (item[3] > 0 if title.endswith('increases') else item[3] < 0)]
        for name, old, new, change, *_ in chosen[:12]:
            report.append(f'- `{name}` {old} → {new} ({change:+d})')
    text = '\n'.join(report) + '\n'
    print(text)
    (REPORT / (label + '.md')).write_text(text)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
        print(text, file=out)
    return {'official': x['TOTAL'], 'fw': y['TOTAL'], 'delta': delta, 'pct': percent}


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
    (REPORT / 'result.json').write_text(json.dumps(data, indent=2) + '\n')
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        for k, v in data.items():
            print(f'{k}={v}', file=out)
    if not passed:
        print('::warning::Oversize; see per-entry deltas above. Upload blocked.')


if __name__ == '__main__':
    try:
        if sys.argv[1] == 'verify':
            verify_package(FW)
        else:
            measure(sys.argv[1])
    except subprocess.CalledProcessError as e:
        raise SystemExit(f'{e.cmd[0]} failed (exit {e.returncode}): {str(e.output)[:500]}') from None

"""Resolve only a published stable tag, then lock and verify the matching binary."""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from patch import check

ROOT = Path(os.environ['RUNNER_TEMP'])
META = ROOT / 'release.json'


def curl(url, dest):
    subprocess.run(['curl', '--proto', '=https', '--proto-redir', '=https', '-fsSL', '--retry', '4',
                    '--output', str(dest), url], check=True)


def output(**fields):
    with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
        for k, v in fields.items():
            print(f'{k}={v}', file=f)


def select():
    curl('https://api.github.com/repos/chen08209/FlClash/releases/latest', META)
    doc = json.loads(META.read_text())
    tag = doc['tag_name']
    check(not doc['draft'] and not doc['prerelease'] and doc['published_at']
          and re.fullmatch(r'v\d+\.\d+\.\d+', tag), 'Expected a published stable FlClash tag')
    repo = '/'.join(urlsplit(doc['html_url']).path.split('/')[1:3])
    check(repo in ('chen08209/FlClash', 'concord-net/FlClash') and
          doc['html_url'] == f'https://github.com/{repo}/releases/tag/{tag}', 'Unexpected upstream')
    name = f'FlClash-{tag[1:]}-android-arm64.apk'
    hits = [a for a in doc['assets'] if a['name'] == name and a['state'] == 'uploaded']
    check(len(hits) == 1, 'No unambiguous official Android arm64 APK on the latest release')
    asset = hits[0]
    check(asset['browser_download_url'] == f'https://github.com/{repo}/releases/download/{tag}/{name}'
          and re.fullmatch(r'sha256:[a-f0-9]{64}', asset.get('digest') or ''), 'Invalid APK link or missing release SHA-256')
    selection = dict(repo=repo, tag=tag, apk=asset['browser_download_url'], size=asset['size'], digest=asset['digest'])
    META.write_text(json.dumps(selection))
    output(repo=repo, tag=tag, official=asset['size'])
    print('Official release:', selection)


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def lock():
    info = json.loads(META.read_text())
    head = info['commit']
    check(re.fullmatch('[a-f0-9]{40}', head), 'Invalid release SHA')
    for path in ('concord', 'plugins/prism_ui'):
        info[path] = git('-C', path, 'rev-parse', 'HEAD')
        check(info[path] == git('rev-parse', 'HEAD:' + path), 'Submodule revision mismatch: ' + path)
    check(not Path('assets/data/fw.yaml').exists(), 'Refusing to overwrite upstream FW files')
    text = Path('.github/workflows/build.yaml').read_text()
    settings = {}
    for key in ('FLUTTER_VERSION', 'NDK_VERSION', 'GO_VERSION', 'CA_BUNDLE', 'CA_BUNDLE_SHA256'):
        m = re.search(rf'''^  {key}: ['"]?([a-zA-Z0-9_.-]+)['"]?\s*$''', text, re.M)
        check(m, 'Review upstream build pin ' + key)
        settings[key] = m[1]
    check(re.fullmatch('cacert-[0-9-]+[.]pem', settings['CA_BUNDLE']) and
          re.fullmatch('[0-9a-f]{64}', settings['CA_BUNDLE_SHA256']), 'Review CA bundle pin')
    info['pins'] = settings
    info['fw'] = os.environ['GITHUB_SHA']
    report = ROOT / 'report'
    report.mkdir(exist_ok=True)
    (report / 'source.json').write_text(json.dumps(info, indent=2) + '\n')
    record = (f"{info['repo']} {info['tag']} @ {head}\nConcord {info['concord']} · Prism {info['plugins/prism_ui']}\n"
              f"FW {info['fw']}\nOfficial Android arm64: {info['size']} bytes ({info['digest']})")
    print(record)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
        print('### Release lock\n```\n' + record + '\n```', file=out)
    output(commit=head, core=info['concord'], **settings)


def download():
    info = json.loads(META.read_text())
    file = ROOT / 'official.apk'
    if file.is_file() and file.stat().st_size == info['size'] and 'sha256:' + hashlib.sha256(file.read_bytes()).hexdigest() == info['digest']:
        print('Verified cached official APK')
        return
    curl(info['apk'], file)
    check(file.stat().st_size == info['size'] and 'sha256:' + hashlib.sha256(file.read_bytes()).hexdigest()
          == info['digest'], 'Official APK hash or length does not match release metadata')


def pinned():
    info = json.loads(Path('fw/release.json').read_text())
    META.write_text(json.dumps(info))
    output(tag=info['tag'], official=info['size'])


{'pinned': pinned, 'select': select, 'lock': lock, 'download': download}[sys.argv[1]]()

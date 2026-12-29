"""Check tracked build pins and submodule revisions."""
import json, os, re, subprocess
from pathlib import Path
from patch import check

def output(**fields):
    with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
        for k, v in fields.items():
            print(f'{k}={v}', file=f)


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def lock():
    info = json.loads(Path('fw/release.json').read_text())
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
    output(tag=info['tag'], core=info['concord'], **settings)


if __name__ == '__main__':
    lock()

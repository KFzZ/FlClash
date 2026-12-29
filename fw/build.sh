#!/usr/bin/env bash
set -euo pipefail
# FW arm64 release: use the upstream stable packaging entry point.
out="$RUNNER_TEMP/FW-arm64.apk"
rm -f "$out"
python3 -u - <<'PY'
import datetime, pathlib, signal, subprocess

def log(msg):
    print('[FW-DIAG]', datetime.datetime.now(datetime.timezone.utc).isoformat(), msg)

def sample():
    try:
        log('resource snapshot')
        for cmd in ('uptime', 'free -m', 'df -h .', 'ps -eo comm,pcpu,rss --sort=-rss'):
            print(*subprocess.getoutput(cmd).splitlines()[:9], sep='\n')
        root = pathlib.Path('/sys/fs/cgroup')
        for key in ('memory.current', 'memory.max', 'memory.peak', 'memory.events'):
            f = root / key
            if f.is_file():
                log(key + ' ' + ' '.join(f.read_text().split()))
    except Exception as exc:
        log(type(exc).__name__)

sample()
p = subprocess.Popen(['dart','tool/package.dart','android','--arch','arm64','--env','stable','-v'])
def forward(sig, frame):
    log('wrapper received ' + signal.Signals(sig).name)
    p.send_signal(sig)
for sig in (signal.SIGTERM, signal.SIGINT):
    signal.signal(sig, forward)
while True:
    try:
        rc = p.wait(timeout=60)
        break
    except subprocess.TimeoutExpired:
        sample()
log('dart returncode=' + str(rc))
sample()
raise SystemExit(rc if rc >= 0 else 128 - rc)
PY
mapfile -t apks < <(find dist -maxdepth 1 -name '*-android-arm64.apk')
[[ ${#apks[@]} == 1 ]] || { echo '::error::Expected exactly one packaged arm64 release APK'; exit 1; }
cp "${apks[0]}" "$out"

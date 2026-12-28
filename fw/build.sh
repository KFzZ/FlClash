#!/usr/bin/env bash
set -euo pipefail
out="$RUNNER_TEMP/FW-arm64.apk"
rm -f "$out"
dart tool/package.dart android --arch arm64 --env stable
mapfile -t apks < <(find dist -maxdepth 1 -name '*-android-arm64.apk')
[[ ${#apks[@]} == 1 ]] || { echo '::error::Expected exactly one packaged arm64 release APK'; exit 1; }
cp "${apks[0]}" "$out"
python fw/apk.py verify

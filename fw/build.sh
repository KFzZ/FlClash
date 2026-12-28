#!/usr/bin/env bash
set -euo pipefail
out="$RUNNER_TEMP/FW-arm64.apk"
rm -f "$out"
export GRADLE_USER_HOME="$RUNNER_TEMP/gradle-fw"
mkdir -p "$GRADLE_USER_HOME"
printf '%s\n' 'org.gradle.workers.max=2' 'org.gradle.jvmargs=-Xmx3840m -XX:MaxMetaspaceSize=1024m -Dfile.encoding=UTF-8' > "$GRADLE_USER_HOME/gradle.properties"
export CARGO_BUILD_JOBS=2
dart tool/package.dart android --arch arm64 --env stable
mapfile -t apks < <(find dist -maxdepth 1 -name '*-android-arm64.apk')
[[ ${#apks[@]} == 1 ]] || { echo '::error::Expected exactly one packaged arm64 release APK'; exit 1; }
cp "${apks[0]}" "$out"

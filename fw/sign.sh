#!/usr/bin/env bash
set -euo pipefail
umask 077
key=android/app/keystore.jks
props=android/local.properties
[[ ! -e "$key" ]]
if [[ -z ${KEYSTORE:-}${KEY_ALIAS:-}${STORE_PASSWORD:-}${KEY_PASSWORD:-} ]]; then
  echo '::warning::No persistent signing key configured. This build uses a one-run release key; later builds cannot update it in place.'
  export STORE_PASSWORD="$(openssl rand -hex 24)"
  KEY_PASSWORD=$STORE_PASSWORD
  KEY_ALIAS=fw
  keytool -genkeypair -storetype PKCS12 -keystore "$key" -alias "$KEY_ALIAS" -storepass:env STORE_PASSWORD -keyalg RSA -keysize 2048 -validity 10000 -dname CN=FW -noprompt
else
  : "${KEYSTORE:?Set all four signing secrets}" "${KEY_ALIAS:?Missing KEY_ALIAS}" "${STORE_PASSWORD:?Missing STORE_PASSWORD}" "${KEY_PASSWORD:?Missing KEY_PASSWORD}"
  printf '%s' "$KEYSTORE" | base64 --decode > "$key"
fi
{
  printf '\nkeyAlias=%s\nstorePassword=%s\nkeyPassword=%s\n' "$KEY_ALIAS" "$STORE_PASSWORD" "$KEY_PASSWORD"
} >> "$props"

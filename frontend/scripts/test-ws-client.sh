#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT
./node_modules/.bin/tsc \
  src/socket/types.ts src/socket/socketClient.ts \
  --ignoreConfig --ignoreDeprecations 6.0 --strict --target es2023 --lib es2023,dom \
  --module commonjs --moduleResolution node \
  --skipLibCheck --outDir "$tmpdir"
SOCKET_CLIENT_JS="$tmpdir/socketClient.js" node --test tests/socketClient.test.cjs

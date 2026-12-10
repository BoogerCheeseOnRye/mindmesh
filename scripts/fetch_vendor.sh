#!/usr/bin/env bash
# Fetch the one vendored dependency, three.js r160, so the cockpit runs offline.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p vendor
curl -sSL https://unpkg.com/three@0.160.0/build/three.module.js -o vendor/three.module.js
echo "wrote vendor/three.module.js ($(wc -c < vendor/three.module.js) bytes)"

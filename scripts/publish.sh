#!/usr/bin/env bash
# Publish this folder to GitHub as one repo.
# The site with GitHub Pages is already live; this script is for a fork or a
# fresh clone that needs its own repository. It needs GITHUB_TOKEN only.
set -euo pipefail
cd "$(dirname "$0")/.."

: "${GITHUB_TOKEN:?set GITHUB_TOKEN first}"
OWNER="${GITHUB_OWNER:-BoogerCheeseOnRye}"
REPO="${GITHUB_REPO:-mindmesh}"
API="https://api.github.com"

echo "checking $OWNER/$REPO"
code=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $GITHUB_TOKEN" "$API/repos/$OWNER/$REPO")
if [ "$code" = "404" ]; then
  echo "creating $OWNER/$REPO"
  curl -sS -X POST "$API/user/repos" \
    -H "Authorization: Bearer $GITHUB_TOKEN" \
    -H "Accept: application/vnd.github+json" \
    -d "{\"name\":\"$REPO\",\"description\":\"On-device brain-computer interface stack built on Meta's Universal Brain Model\",\"private\":false,\"auto_init\":false}" \
    >/dev/null
elif [ "$code" != "200" ]; then
  echo "unexpected status $code; stopping" >&2
  exit 1
fi

[ -d .git ] || git init -b main >/dev/null
git add -A
git -c user.name="BoogerCheeseOnRye" -c user.email="boogercheeseonrye@users.noreply.github.com" \
  commit -m "MindMesh 0.1: encoder, geometry, compression, router, consent sealing, cockpit" || true
git remote remove origin 2>/dev/null || true
git remote add origin "https://x-access-token:$GITHUB_TOKEN@github.com/$OWNER/$REPO.git"
git push -u origin main
git remote set-url origin "https://github.com/$OWNER/$REPO.git"
echo "done: https://github.com/$OWNER/$REPO"

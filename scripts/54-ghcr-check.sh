#!/usr/bin/env bash
# Check that the GHCR images can be pulled anonymously (Argo CD/kind need this).
source "$(dirname "$0")/lib.sh"
trap - ERR; set +e
for img in registerme-backend registerme-frontend; do
  token=$(curl -s "https://ghcr.io/token?scope=repository:satya8848/$img:pull" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("token",""))' 2>/dev/null)
  code=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $token" \
    -H 'Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.v2+json' \
    "https://ghcr.io/v2/satya8848/$img/manifests/latest")
  if [[ $code == 200 ]]; then echo "✔ $img is public"
  else echo "✘ $img not pullable anonymously (HTTP $code)"
       echo "   Fix once: https://github.com/users/Satya8848/packages/container/$img/settings → Change visibility → Public"
  fi
done

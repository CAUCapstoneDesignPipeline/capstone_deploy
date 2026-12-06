#!/usr/bin/env bash
# Runs the calling repository's own image smoke against TEST_IMAGE. The caller's source is in ./source.
set -euo pipefail
: "${COMPONENT:?}" "${TEST_IMAGE:?}"
case "$COMPONENT" in
  be) cd source && python3 deploy/pipeline/image-smoke.py ;;
  web) cd source && PROXY_TEST_HELPER=capstone-web-proxy-helper python3 deploy/image-smoke.py ;;
  ai) docker run --rm --platform linux/amd64 --entrypoint python \
        -v "$PWD/source/deploy/gcp/image_smoke.py:/opt/image_smoke.py:ro" "$TEST_IMAGE" /opt/image_smoke.py ;;
  *) echo 'unknown component'; exit 1 ;;
esac

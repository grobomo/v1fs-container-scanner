#!/usr/bin/env bash
# Convenience wrapper around the V1FS scanner container.
#
# Usage:
#   ./scan.sh                       # Scans an auto-generated EICAR file
#   ./scan.sh path/to/file.bin      # Scans a single host file
#   ./scan.sh path/to/directory     # Scans every file in a directory
#
# Requires: docker (with compose plugin) and a populated .env file.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ ! -f .env ]]; then
    echo "error: .env not found. Copy .env.example to .env and set V1_API_KEY / V1_REGION." >&2
    exit 1
fi

# Build the image once; subsequent runs are cached.
docker compose build --quiet v1fs-scanner

if [[ $# -eq 0 ]]; then
    docker compose run --rm v1fs-scanner
    exit $?
fi

HOST_TARGET="$1"
shift || true

if [[ ! -e "$HOST_TARGET" ]]; then
    echo "error: target not found on host: $HOST_TARGET" >&2
    exit 1
fi

ABS_TARGET="$(cd "$(dirname "$HOST_TARGET")" && pwd)/$(basename "$HOST_TARGET")"
MOUNT_DIR="$(dirname "$ABS_TARGET")"
CONTAINER_TARGET="/scan-target/$(basename "$ABS_TARGET")"

docker compose run --rm \
    -v "$MOUNT_DIR:/scan-target:ro" \
    v1fs-scanner "$CONTAINER_TARGET" "$@"

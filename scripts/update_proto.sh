#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

# Fetch the vendored proto for a ref of the mcpd-proto repository.
# PROTO_VERSION names a git ref; it defaults to the ref recorded in proto/PROTO_VERSION.

PROTO_DIR="proto"
VERSION_FILE="${PROTO_DIR}/PROTO_VERSION"
PROTO_PATH_IN_REPO="plugins/v1/plugin.proto"
REPO_URL="https://raw.githubusercontent.com/mozilla-ai/mcpd-proto"

if [[ -z "${PROTO_VERSION:-}" ]]; then
  if [[ ! -f "$VERSION_FILE" ]]; then
    echo "No ref given and ${VERSION_FILE} is missing." >&2
    echo "Set PROTO_VERSION to a tag, for example PROTO_VERSION=v0.1.1 make update-proto" >&2
    exit 1
  fi
  PROTO_VERSION="$(tr -d '[:space:]' < "$VERSION_FILE")"
fi

URL="${REPO_URL}/${PROTO_VERSION}/${PROTO_PATH_IN_REPO}"
echo "Fetching ${PROTO_PATH_IN_REPO} at ${PROTO_VERSION}..."

mkdir -p "$PROTO_DIR"
if ! curl -fsSL "$URL" -o "${PROTO_DIR}/plugin.proto"; then
  echo "Could not download the proto for ref ${PROTO_VERSION}." >&2
  echo "  ${URL}" >&2
  exit 1
fi

printf '%s\n' "$PROTO_VERSION" > "$VERSION_FILE"

echo "Vendored ${PROTO_DIR}/plugin.proto at ${PROTO_VERSION}."
echo "Run 'make generate-protos' to rebuild the bindings."

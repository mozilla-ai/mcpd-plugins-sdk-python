#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

# Fetch the vendored proto for a ref of the mcpd-proto repository.
# PROTO_VERSION names a git ref; it defaults to the ref recorded in proto/PROTO_VERSION.

PROTO_DIR="proto"
VERSION_FILE="${PROTO_DIR}/PROTO_VERSION"
PROTO_PATH_IN_REPO="plugins/v1/plugin.proto"
REPO_URL="https://raw.githubusercontent.com/mozilla-ai/mcpd-proto"
EXPECTED_PACKAGE="package mozilla.mcpd.plugins.v1;"

if [[ -z "${PROTO_VERSION:-}" ]]; then
  if [[ ! -f "$VERSION_FILE" ]]; then
    echo "No ref given and ${VERSION_FILE} is missing." >&2
    echo "Set PROTO_VERSION to a tag, for example PROTO_VERSION=v0.1.1 make update-proto" >&2
    exit 1
  fi
  PROTO_VERSION="$(tr -d '[:space:]' < "$VERSION_FILE")"
fi

# The ref is interpolated into a URL path, so a traversal sequence would redirect the
# fetch to another repository. Reject anything that is not a plain ref name.
if [[ "$PROTO_VERSION" == *..* ]] || [[ ! "$PROTO_VERSION" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]*[A-Za-z0-9]$ ]]; then
  echo "Refusing ref '${PROTO_VERSION}': expected a plain tag or branch name." >&2
  exit 1
fi

URL="${REPO_URL}/${PROTO_VERSION}/${PROTO_PATH_IN_REPO}"
echo "Fetching ${PROTO_PATH_IN_REPO} at ${PROTO_VERSION}..."

TMP_PROTO="$(mktemp)"
trap 'rm -f "$TMP_PROTO"' EXIT

# Download to a temporary file, so a failed or unexpected response never overwrites the
# known-good vendored proto. HTTPS is required for the request and for any redirect.
if ! curl --fail --silent --show-error --location \
          --proto '=https' --proto-redir '=https' --max-redirs 3 \
          --output "$TMP_PROTO" --url "$URL"; then
  echo "Could not download the proto for ref ${PROTO_VERSION}." >&2
  echo "  ${URL}" >&2
  exit 1
fi

if ! grep -qF "$EXPECTED_PACKAGE" "$TMP_PROTO"; then
  echo "Downloaded file does not declare '${EXPECTED_PACKAGE}', so it is not the plugin proto." >&2
  echo "  ${URL}" >&2
  exit 1
fi

mkdir -p "$PROTO_DIR"
mv "$TMP_PROTO" "${PROTO_DIR}/plugin.proto"
printf '%s\n' "$PROTO_VERSION" > "$VERSION_FILE"

echo "Vendored ${PROTO_DIR}/plugin.proto at ${PROTO_VERSION}."
echo "Run 'make generate-protos' to rebuild the bindings."

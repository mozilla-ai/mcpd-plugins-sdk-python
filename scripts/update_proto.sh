#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

# Vendor the plugin proto for a ref of the mcpd-proto repository.
# PROTO_VERSION names a git ref; it defaults to the ref recorded in proto/PROTO_VERSION.

# shellcheck source=scripts/proto_source.sh
source "$(dirname "$0")/proto_source.sh"

REF="$(proto_ref)"
validate_proto_ref "$REF"

echo "Fetching ${PROTO_PATH_IN_REPO} at ${REF}..."

TMP_PROTO="$(mktemp)"
trap 'rm -f "$TMP_PROTO"' EXIT

# Download to a temporary file, so a failed or unexpected response never overwrites the
# known-good vendored proto.
fetch_proto "$REF" "$TMP_PROTO"

mkdir -p "$PROTO_DIR"
mv "$TMP_PROTO" "$VENDORED_PROTO"
printf '%s\n' "$REF" > "$VERSION_FILE"

echo "Vendored ${VENDORED_PROTO} at ${REF}."
echo "Run 'make generate-protos' to rebuild the bindings."

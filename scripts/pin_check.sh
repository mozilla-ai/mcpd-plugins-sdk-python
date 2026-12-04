#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

# Fail when the vendored proto does not match the recorded ref upstream.
# This needs network access and no protoc, which is why it runs in CI rather than in a
# developer hook. It catches an upstream change or a hand edit that alters no generated
# bytes, which the codegen check cannot see.

# shellcheck source=scripts/proto_source.sh
source "$(dirname "$0")/proto_source.sh"

REF="$(recorded_proto_ref)"
validate_proto_ref "$REF"

if [[ ! -f "$VENDORED_PROTO" ]]; then
  echo "Vendored proto not found: ${VENDORED_PROTO}" >&2
  exit 1
fi

TMP_PROTO="$(mktemp)"
trap 'rm -f "$TMP_PROTO"' EXIT

fetch_proto "$REF" "$TMP_PROTO"

if ! diff -u "$VENDORED_PROTO" "$TMP_PROTO" --label "vendored/plugin.proto" --label "upstream@${REF}/plugin.proto"; then
  echo >&2
  echo "The vendored proto does not match mcpd-proto at ${REF}." >&2
  echo "Run 'make update-proto' and 'make generate-protos', then commit the result." >&2
  exit 1
fi

echo "Vendored proto matches mcpd-proto at ${REF}."

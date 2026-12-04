#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

# Fail when the committed bindings do not match the vendored proto.
# Generation runs through scripts/generate_protos.sh, so the check and the generator
# cannot drift apart.

COMMITTED_DIR="src/mcpd_plugins/v1/plugins"
GENERATED_FILES=(plugin_pb2.py plugin_pb2_grpc.py)

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

./scripts/generate_protos.sh "$TMP_DIR" >/dev/null

status=0
for f in "${GENERATED_FILES[@]}"; do
  if ! diff -u "${COMMITTED_DIR}/${f}" "${TMP_DIR}/${f}" --label "committed/${f}" --label "regenerated/${f}"; then
    status=1
  fi
done

if (( status != 0 )); then
  echo >&2
  echo "Committed bindings do not match proto/plugin.proto." >&2
  echo "Run 'make generate-protos' and commit the result." >&2
fi

exit "$status"

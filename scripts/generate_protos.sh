#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

# Generate Python bindings from the vendored proto.
# The vendored proto is the only input, so generation needs no network access.
# The first argument overrides the output directory, which the codegen check uses.

PROTO_DIR="proto"
PROTO_FILE="${PROTO_DIR}/plugin.proto"
OUTPUT_DIR="${1:-src/mcpd_plugins/v1/plugins}"

if [[ ! -f "$PROTO_FILE" ]]; then
  echo "Vendored proto not found: ${PROTO_FILE}" >&2
  echo "Run 'make update-proto' to fetch it." >&2
  exit 1
fi

mkdir -p "$OUTPUT_DIR"

# NOTE: --proto_path must be the proto's own directory, so the file's canonical name stays
# plugin.proto. Compiling it under any other name changes the descriptor and every byte offset.
uv run python -m grpc_tools.protoc \
    --proto_path="$PROTO_DIR" \
    --python_out="$OUTPUT_DIR" \
    --grpc_python_out="$OUTPUT_DIR" \
    "$PROTO_FILE"

# protoc emits a top-level import for the sibling module, which fails inside a package.
sed -i.bak 's/^import plugin_pb2/from . import plugin_pb2/' "${OUTPUT_DIR}/plugin_pb2_grpc.py"
rm -f "${OUTPUT_DIR}/plugin_pb2_grpc.py.bak"

# NOTE: sed exits zero when its pattern matches nothing, so the rewrite is asserted here.
# An unpatched module imports plugin_pb2 as a top-level module and fails inside the package.
# The codegen check cannot catch this, because both sides of its diff would be unpatched.
if ! grep -q '^from \. import plugin_pb2' "${OUTPUT_DIR}/plugin_pb2_grpc.py"; then
    echo "Refusing the bindings: the sibling import rewrite matched nothing." >&2
    echo "protoc may have changed the import it emits, so update the rewrite in $0." >&2
    exit 1
fi

[[ -f "${OUTPUT_DIR}/__init__.py" ]] || : > "${OUTPUT_DIR}/__init__.py"

echo "Generated bindings in ${OUTPUT_DIR} from ${PROTO_FILE}."

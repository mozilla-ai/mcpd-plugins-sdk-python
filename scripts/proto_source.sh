# Shared location and fetch helpers for the plugin proto.
# Sourced by scripts/update_proto.sh and scripts/pin_check.sh, so the ref validation and
# the fetch exist in one place.

PROTO_DIR="proto"
VERSION_FILE="${PROTO_DIR}/PROTO_VERSION"
VENDORED_PROTO="${PROTO_DIR}/plugin.proto"
PROTO_PATH_IN_REPO="plugins/v1/plugin.proto"
REPO_URL="https://raw.githubusercontent.com/mozilla-ai/mcpd-proto"
EXPECTED_PACKAGE="package mozilla.mcpd.plugins.v1;"

# Print the ref to use: PROTO_VERSION when set, otherwise the recorded ref.
# Print the ref this repository records, ignoring any override.
# NOTE: A check that asks whether the vendored proto still matches its record must read the
# record, so it calls this rather than proto_ref.
recorded_proto_ref() {
  if [[ ! -f "$VERSION_FILE" ]]; then
    echo "${VERSION_FILE} is missing, so there is no recorded ref." >&2
    return 1
  fi
  tr -d '[:space:]' < "$VERSION_FILE"
  printf '\n'
}

# Print the ref an update targets, which PROTO_VERSION may override.
proto_ref() {
  if [[ -n "${PROTO_VERSION:-}" ]]; then
    printf '%s\n' "$PROTO_VERSION"
    return 0
  fi
  if ! recorded_proto_ref; then
    echo "Set PROTO_VERSION to a tag, for example PROTO_VERSION=v0.1.1 make update-proto" >&2
    return 1
  fi
}

# Reject a ref that is not a plain tag or branch name.
# NOTE: The ref is interpolated into a URL path, so a traversal sequence would redirect the
# fetch to another repository.
validate_proto_ref() {
  local ref="$1"
  if [[ "$ref" == *..* ]] || [[ ! "$ref" =~ ^[A-Za-z0-9]([A-Za-z0-9._/-]*[A-Za-z0-9])?$ ]]; then
    echo "Refusing ref '${ref}': expected a plain tag or branch name." >&2
    return 1
  fi
  # The pattern above admits branch names, so it would also admit a commit SHA. A SHA pins
  # immutably and a tag does not, and a reader cannot tell which policy applies from the
  # value alone. Refuse the shape rather than silently treat it as a tag.
  if [[ "$ref" =~ ^[0-9a-f]{40}$ ]] || [[ "$ref" =~ ^[0-9a-f]{64}$ ]]; then
    echo "Refusing ref '${ref}': this is a commit SHA, and ${VERSION_FILE} records a tag." >&2
    echo "Pinning by commit needs its own policy, so change the validator deliberately." >&2
    return 1
  fi
}

# Download the proto for a validated ref into the named destination file.
# HTTPS is required for the request and for every redirect.
fetch_proto() {
  local ref="$1" dest="$2"

  # NOTE: The guard runs here, so no caller can reach the network with an unchecked ref.
  validate_proto_ref "$ref" || return 1

  local url="${REPO_URL}/${ref}/${PROTO_PATH_IN_REPO}"

  if ! curl --fail --silent --show-error --location \
            --proto '=https' --proto-redir '=https' --max-redirs 3 \
            --output "$dest" --url "$url"; then
    echo "Could not download the proto for ref ${ref}." >&2
    echo "  ${url}" >&2
    return 1
  fi

  if ! grep -qF "$EXPECTED_PACKAGE" "$dest"; then
    echo "Downloaded file does not declare '${EXPECTED_PACKAGE}', so it is not the plugin proto." >&2
    echo "  ${url}" >&2
    return 1
  fi
}

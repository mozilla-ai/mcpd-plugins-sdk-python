"""Unit tests for the proto ref guard in scripts/proto_source.sh."""

import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HELPER = REPO_ROOT / "scripts" / "proto_source.sh"

REJECTION_MARKER = "Refusing ref"

ACCEPTED_REFS = [
    # A single character is a legal tag or branch name, so the guard must not require two.
    "v",
    "a",
    "v0.1.1",
    "v0.0.3",
    "main",
    "release/v1",
    "feature/my-branch",
]

# Traversal and shell metacharacters, which must not reach the fetch, and long hex refs,
# which are commit SHAs where the recorded value is documented as a tag. The hex refs are
# repeated characters so that a secret scanner does not read them as high entropy values.
REJECTED_REFS = [
    "../../other-org/evil/main",
    "v0.1.1/../../other-org/evil/main",
    "/etc/passwd",
    "a..b",
    "v0.1.1;id",
    "v0.1.1$(id)",
    "v0.1.1 && id",
    "v0.1.1\nmain",
    "-leading",
    "trailing-",
    "",
    "a" * 40,
    "a" * 64,
]


def validate(ref: str) -> subprocess.CompletedProcess:
    """Run the guard against one ref without touching the network."""
    return subprocess.run(
        ["bash", "-c", f'set -euo pipefail; source "{HELPER}"; validate_proto_ref "$1"', "_", ref],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


@pytest.mark.parametrize("ref", ACCEPTED_REFS)
def test_plain_tag_and_branch_names_are_accepted(ref):
    """A plain tag or branch name should pass the guard."""
    result = validate(ref)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("ref", REJECTED_REFS)
def test_unsafe_and_ambiguous_refs_are_rejected(ref):
    """A traversal, an injection shape or a long hex ref should be refused by name."""
    result = validate(ref)
    assert result.returncode != 0
    # An exit code alone does not distinguish the guard from a later failure, so the
    # rejection message is what the assertion rests on.
    assert REJECTION_MARKER in result.stderr


def test_rejection_names_the_offending_ref():
    """The rejection message should quote the ref, so a caller can see what was refused."""
    result = validate("../../other-org/evil/main")
    assert "'../../other-org/evil/main'" in result.stderr


def test_commit_sha_rejection_explains_the_tag_policy():
    """A long hex ref should be refused with the reason, not the generic message."""
    result = validate("a" * 40)
    assert "commit SHA" in result.stderr


def fetch(ref: str, dest: str) -> subprocess.CompletedProcess:
    """Run the fetch helper against one ref."""
    return subprocess.run(
        ["bash", "-c", f'set -euo pipefail; source "{HELPER}"; fetch_proto "$1" "$2"', "_", ref, dest],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def test_fetch_applies_the_guard_itself(tmp_path):
    """The fetch helper should refuse an unsafe ref rather than trust its caller to check."""
    dest = tmp_path / "out.proto"

    result = fetch("../../other-org/evil/main", str(dest))

    assert result.returncode != 0
    # The guard must be what rejects it, not a later download failure.
    assert REJECTION_MARKER in result.stderr
    assert not dest.exists()


def run_helper(snippet: str, env: dict[str, str]) -> subprocess.CompletedProcess:
    """Run one snippet against the sourced helper under a given environment."""
    return subprocess.run(
        ["bash", "-c", f'set -euo pipefail; source "{HELPER}"; {snippet}'],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env={**os.environ, **env},
    )


OVERRIDE = "v9.9.9-unrecorded"


def test_recorded_ref_ignores_the_environment_override():
    """The pin check reads the recorded ref, so an override must not be able to make it pass."""
    recorded = (REPO_ROOT / "proto" / "PROTO_VERSION").read_text().strip()
    result = run_helper("recorded_proto_ref", {"PROTO_VERSION": OVERRIDE})
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == recorded


def test_update_ref_honors_the_environment_override():
    """An update may target a ref other than the recorded one, so the override still applies there."""
    result = run_helper("proto_ref", {"PROTO_VERSION": OVERRIDE})
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == OVERRIDE

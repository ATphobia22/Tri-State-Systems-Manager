from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from provenance_ledger.merkle_ledger import compute_merkle_root, sha256_bytes


class DeterministicRollbackError(RuntimeError):
    """Raised when a rollback target is missing or cryptographic chain integrity fails."""


@dataclass(frozen=True)
class RollbackCheckpoint:
    sequence: int
    timestamp_utc: str
    label: str
    state_sha256: str
    previous_checkpoint_sha256: str
    checkpoint_sha256: str
    merkle_root: str
    state_payload: dict[str, Any]


class DeterministicRollbackManager:
    """Append-only deterministic state checkpoint & Merkle-verified rollback engine."""

    def __init__(self, checkpoint_jsonl_path: Path) -> None:
        self.path = checkpoint_jsonl_path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def read_checkpoints(self) -> list[RollbackCheckpoint]:
        if not self.path.exists():
            return []
        checkpoints: list[RollbackCheckpoint] = []
        with self.path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    checkpoints.append(RollbackCheckpoint(**json.loads(line)))
        return checkpoints

    def verify_chain(self) -> tuple[bool, str]:
        checkpoints = self.read_checkpoints()
        expected_prev = "0" * 64
        leaves: list[str] = []
        for cp in checkpoints:
            if cp.previous_checkpoint_sha256 != expected_prev:
                return False, f"Rollback chain break at sequence {cp.sequence}"
            canonical_state = json.dumps(cp.state_payload, sort_keys=True).encode("utf-8")
            if sha256_bytes(canonical_state) != cp.state_sha256:
                return False, f"State payload hash mismatch at sequence {cp.sequence}"
            envelope = json.dumps(
                {
                    "sequence": cp.sequence,
                    "timestamp_utc": cp.timestamp_utc,
                    "label": cp.label,
                    "state_sha256": cp.state_sha256,
                    "previous_checkpoint_sha256": cp.previous_checkpoint_sha256,
                },
                sort_keys=True,
            ).encode("utf-8")
            recomputed = sha256_bytes(envelope)
            if recomputed != cp.checkpoint_sha256:
                return False, f"Checkpoint envelope tamper at sequence {cp.sequence}"
            leaves.append(recomputed)
            if compute_merkle_root(leaves) != cp.merkle_root:
                return False, f"Merkle root mismatch at sequence {cp.sequence}"
            expected_prev = recomputed
        return True, f"VERIFIED: {len(checkpoints)} deterministic checkpoints intact"

    def commit_checkpoint(self, label: str, state_payload: dict[str, Any]) -> RollbackCheckpoint:
        ok, reason = self.verify_chain()
        if not ok:
            raise DeterministicRollbackError(f"FAIL-CLOSED: {reason}")
        existing = self.read_checkpoints()
        seq = len(existing) + 1
        prev_hash = existing[-1].checkpoint_sha256 if existing else "0" * 64
        now_utc = datetime.now(timezone.utc).isoformat()
        state_sha = sha256_bytes(json.dumps(state_payload, sort_keys=True).encode("utf-8"))
        envelope = json.dumps(
            {
                "sequence": seq,
                "timestamp_utc": now_utc,
                "label": label,
                "state_sha256": state_sha,
                "previous_checkpoint_sha256": prev_hash,
            },
            sort_keys=True,
        ).encode("utf-8")
        cp_sha = sha256_bytes(envelope)
        leaves = [c.checkpoint_sha256 for c in existing] + [cp_sha]
        merkle_root = compute_merkle_root(leaves)
        cp = RollbackCheckpoint(
            sequence=seq,
            timestamp_utc=now_utc,
            label=label,
            state_sha256=state_sha,
            previous_checkpoint_sha256=prev_hash,
            checkpoint_sha256=cp_sha,
            merkle_root=merkle_root,
            state_payload=state_payload,
        )
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(cp)) + "\n")
        return cp

    def rollback_to_sequence(self, target_sequence: int) -> RollbackCheckpoint:
        ok, reason = self.verify_chain()
        if not ok:
            raise DeterministicRollbackError(f"FAIL-CLOSED: Cannot rollback corrupted chain: {reason}")
        checkpoints = self.read_checkpoints()
        target = next((c for c in checkpoints if c.sequence == target_sequence), None)
        if target is None:
            raise DeterministicRollbackError(f"Rollback target sequence {target_sequence} not found.")
        return self.commit_checkpoint(
            label=f"ROLLBACK_TO_SEQ_{target_sequence}",
            state_payload=target.state_payload,
        )

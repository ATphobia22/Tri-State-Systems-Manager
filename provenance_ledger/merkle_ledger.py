from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_pair(left_hex: str, right_hex: str) -> str:
    return hashlib.sha256(bytes.fromhex(left_hex) + bytes.fromhex(right_hex)).hexdigest()


def compute_merkle_root(leaf_hashes: list[str]) -> str:
    if not leaf_hashes:
        return sha256_bytes(b"TSM_EMPTY_MERKLE_TREE")
    level = list(leaf_hashes)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [sha256_pair(level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


@dataclass
class LedgerEntry:
    sequence: int
    timestamp_utc: str
    artifact_path: str
    artifact_sha256: str
    epistemic_class: Literal["OBSERVED", "DERIVED", "SCENARIO", "REGULATORY"]
    certification_state: Literal["SCREENING_UNVERIFIED", "PE_CERTIFIED"]
    pe_license_number: str | None
    pe_full_name: str | None
    previous_leaf_hash: str
    leaf_hash: str
    merkle_root: str


class MerkleProvenanceLedger:
    def __init__(self, ledger_jsonl_path: Path) -> None:
        self.ledger_path = ledger_jsonl_path
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)

    def read_entries(self) -> list[LedgerEntry]:
        if not self.ledger_path.exists():
            return []
        entries: list[LedgerEntry] = []
        with self.ledger_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    entries.append(LedgerEntry(**json.loads(line)))
        return entries

    def append_artifact(
        self,
        artifact_path: Path,
        epistemic_class: Literal["OBSERVED", "DERIVED", "SCENARIO", "REGULATORY"],
        pe_license_number: str | None = None,
        pe_full_name: str | None = None,
    ) -> LedgerEntry:
        if not artifact_path.exists():
            raise FileNotFoundError(f"Cannot hash missing artifact: {artifact_path}")

        if (pe_license_number is None) != (pe_full_name is None):
            raise ValueError("FAIL-CLOSED: Both PE license number and full name are required for certification.")

        cert_state: Literal["SCREENING_UNVERIFIED", "PE_CERTIFIED"] = (
            "PE_CERTIFIED" if pe_license_number and pe_full_name else "SCREENING_UNVERIFIED"
        )

        file_hash = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        existing = self.read_entries()
        seq = len(existing) + 1
        prev_hash = existing[-1].leaf_hash if existing else "0" * 64
        now_utc = datetime.now(timezone.utc).isoformat()

        canonical_payload = json.dumps(
            {
                "sequence": seq,
                "timestamp_utc": now_utc,
                "artifact_path": str(artifact_path),
                "artifact_sha256": file_hash,
                "epistemic_class": epistemic_class,
                "certification_state": cert_state,
                "pe_license_number": pe_license_number,
                "pe_full_name": pe_full_name,
                "previous_leaf_hash": prev_hash,
            },
            sort_keys=True,
        ).encode("utf-8")

        leaf_hash = sha256_bytes(canonical_payload)
        all_leaves = [e.leaf_hash for e in existing] + [leaf_hash]
        merkle_root = compute_merkle_root(all_leaves)

        entry = LedgerEntry(
            sequence=seq,
            timestamp_utc=now_utc,
            artifact_path=str(artifact_path),
            artifact_sha256=file_hash,
            epistemic_class=epistemic_class,
            certification_state=cert_state,
            pe_license_number=pe_license_number,
            pe_full_name=pe_full_name,
            previous_leaf_hash=prev_hash,
            leaf_hash=leaf_hash,
            merkle_root=merkle_root,
        )
        with self.ledger_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(entry)) + "\n")
        return entry

    def verify_integrity(self) -> tuple[bool, str]:
        entries = self.read_entries()
        running_leaves: list[str] = []
        expected_prev = "0" * 64

        for entry in entries:
            if entry.previous_leaf_hash != expected_prev:
                return False, f"Chain break at sequence {entry.sequence}: previous_leaf_hash mismatch."

            canonical_payload = json.dumps(
                {
                    "sequence": entry.sequence,
                    "timestamp_utc": entry.timestamp_utc,
                    "artifact_path": entry.artifact_path,
                    "artifact_sha256": entry.artifact_sha256,
                    "epistemic_class": entry.epistemic_class,
                    "certification_state": entry.certification_state,
                    "pe_license_number": entry.pe_license_number,
                    "pe_full_name": entry.pe_full_name,
                    "previous_leaf_hash": entry.previous_leaf_hash,
                },
                sort_keys=True,
            ).encode("utf-8")

            recomputed_leaf = sha256_bytes(canonical_payload)
            if recomputed_leaf != entry.leaf_hash:
                return False, f"Leaf tamper detected at sequence {entry.sequence}."

            running_leaves.append(recomputed_leaf)
            recomputed_root = compute_merkle_root(running_leaves)
            if recomputed_root != entry.merkle_root:
                return False, f"Merkle root mismatch at sequence {entry.sequence}."

            art_file = Path(entry.artifact_path)
            if art_file.exists():
                actual_disk_hash = hashlib.sha256(art_file.read_bytes()).hexdigest()
                if actual_disk_hash != entry.artifact_sha256:
                    return False, f"On-disk artifact hash drift for {entry.artifact_path}."

            expected_prev = recomputed_leaf

        return True, f"VERIFIED: {len(entries)} Merkle entries intact. Root={running_leaves[-1] if running_leaves else 'EMPTY'}"

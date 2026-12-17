#!/usr/bin/env python3
"""Phase 2 Step 1: Validate raw Phase 1 dataset integrity and source provenance."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

TRANSFORMATION_VERSION = "1.0.0"


class RawIntegrityError(RuntimeError):
    """Raised when a raw source file or manifest entry fails integrity validation."""


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file using chunked reads."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_raw_datasets(
    root: Path,
    manifest_path: Path | None = None,
    source_records_path: Path | None = None,
    report_path: Path | None = None,
) -> dict:
    """Verify every Phase 1 raw file against data/MANIFEST.json and data/source_records.csv.

    Never modifies data/raw/ or rewrites data/MANIFEST.json.
    """
    manifest_file = manifest_path or (root / "data" / "MANIFEST.json")
    sources_file = source_records_path or (root / "data" / "source_records.csv")

    if not manifest_file.is_file():
        raise RawIntegrityError(f"Missing raw manifest: {manifest_file}")
    if not sources_file.is_file():
        raise RawIntegrityError(f"Missing source records CSV: {sources_file}")

    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    entries = manifest.get("files", [])
    if not entries:
        raise RawIntegrityError("Raw manifest contains zero file entries.")

    with sources_file.open("r", encoding="utf-8", newline="") as f:
        source_rows = {row["source_record_id"]: row for row in csv.DictReader(f)}

    verified_records = []
    errors = []

    for entry in entries:
        rel_path = entry.get("relative_path", "")
        fp = root / rel_path
        src_rec_id = entry.get("source_record_id", "")

        if not fp.is_file():
            errors.append(f"MISSING_FILE: {rel_path}")
            continue

        actual_size = fp.stat().st_size
        actual_sha = sha256_file(fp)
        expected_size = entry.get("file_size_bytes")
        expected_sha = entry.get("sha256")

        if actual_size != expected_size:
            errors.append(f"SIZE_MISMATCH: {rel_path} expected={expected_size} actual={actual_size}")
            continue
        if actual_sha != expected_sha:
            errors.append(f"SHA256_MISMATCH: {rel_path} expected={expected_sha} actual={actual_sha}")
            continue

        sr = source_rows.get(src_rec_id)
        if not sr:
            errors.append(f"MISSING_SOURCE_RECORD: {src_rec_id} for {rel_path}")
            continue

        required_meta = ("source_url", "retrieved_at", "license", "data_origin", "verification_status")
        missing_meta = [k for k in required_meta if not sr.get(k, "").strip()]
        if missing_meta:
            errors.append(f"INCOMPLETE_SOURCE_META: {src_rec_id} missing {missing_meta}")
            continue

        if sr.get("checksum_sha256") != actual_sha:
            errors.append(f"SOURCE_CSV_SHA_MISMATCH: {src_rec_id}")
            continue

        if (
            sr.get("source_url") != entry.get("source_url")
            or sr.get("retrieved_at") != entry.get("retrieval_date")
            or sr.get("license") != entry.get("license")
            or sr.get("verification_status") != entry.get("verification_status")
        ):
            errors.append(f"METADATA_MISMATCH_WITH_MANIFEST: {src_rec_id}")
            continue

        verified_records.append({
            "relative_path": rel_path,
            "source_record_id": src_rec_id,
            "source_id": entry.get("source_id"),
            "source_url": sr["source_url"],
            "retrieved_at": sr["retrieved_at"],
            "effective_date": sr.get("effective_date", ""),
            "license": sr["license"],
            "data_origin": sr["data_origin"],
            "verification_status": sr["verification_status"],
            "file_size_bytes": actual_size,
            "sha256": actual_sha,
            "status": "VERIFIED_INTACT",
        })

    report = {
        "transformation_script": "scripts/data/validate_raw.py",
        "transformation_version": TRANSFORMATION_VERSION,
        "manifest_total": len(entries),
        "verified_count": len(verified_records),
        "error_count": len(errors),
        "errors": errors,
        "verified_files": verified_records,
    }

    if errors:
        raise RawIntegrityError("Raw integrity check failed:\n" + "\n".join(errors))

    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    report_out = root / "data" / "processed" / "reports" / "raw_integrity_report.json"
    result = validate_raw_datasets(root, report_path=report_out)
    print(f"RAW INTEGRITY PASS: {result['verified_count']}/{result['manifest_total']} files verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

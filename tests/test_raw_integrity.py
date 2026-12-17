import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "data"))

from validate_raw import RawIntegrityError, sha256_file, validate_raw_datasets


class TestRawIntegrity(unittest.TestCase):
    def test_real_raw_manifest_matches_disk(self):
        report = validate_raw_datasets(ROOT)
        self.assertEqual(report["manifest_total"], 13)
        self.assertEqual(report["verified_count"], 13)
        self.assertEqual(report["error_count"], 0)
        for item in report["verified_files"]:
            fp = ROOT / item["relative_path"]
            self.assertEqual(sha256_file(fp), item["sha256"])

    def test_missing_raw_file_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "data" / "raw" / "manual").mkdir(parents=True)
            manifest = {
                "files": [
                    {
                        "relative_path": "data/raw/manual/missing.csv",
                        "file_size_bytes": 10,
                        "sha256": "0" * 64,
                        "source_id": "DS-14",
                        "source_record_id": "SRC_MISSING",
                        "source_url": "https://example.com",
                        "retrieval_date": "2026-12-18",
                        "license": "Test",
                        "verification_status": "VERIFIED",
                    }
                ]
            }
            (tmp_root / "data" / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
            (tmp_root / "data" / "source_records.csv").write_text(
                "source_record_id,source_id,source_name,source_url,retrieved_at,effective_date,publication_date,file_name,file_format,file_size_bytes,checksum_sha256,license,data_origin,verification_status,notes\n",
                encoding="utf-8",
            )
            with self.assertRaises(RawIntegrityError) as ctx:
                validate_raw_datasets(tmp_root)
            self.assertIn("MISSING_FILE", str(ctx.exception))

    def test_sha_mismatch_raises_and_raw_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "data" / "raw" / "manual").mkdir(parents=True)
            sample = tmp_root / "data" / "raw" / "manual" / "sample.csv"
            sample.write_text("a,b\n1,2\n", encoding="utf-8")
            manifest = {
                "files": [
                    {
                        "relative_path": "data/raw/manual/sample.csv",
                        "file_size_bytes": sample.stat().st_size,
                        "sha256": "f" * 64,
                        "source_id": "DS-14",
                        "source_record_id": "SRC_SAMPLE",
                        "source_url": "https://example.com",
                        "retrieval_date": "2026-12-18",
                        "license": "Test",
                        "verification_status": "VERIFIED",
                    }
                ]
            }
            (tmp_root / "data" / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
            (tmp_root / "data" / "source_records.csv").write_text(
                f"source_record_id,source_id,source_name,source_url,retrieved_at,effective_date,publication_date,file_name,file_format,file_size_bytes,checksum_sha256,license,data_origin,verification_status,notes\n"
                f"SRC_SAMPLE,DS-14,Sample,https://example.com,2026-12-18,,,sample.csv,CSV,{sample.stat().st_size},{'f'*64},Test,manual_verified,VERIFIED,note\n",
                encoding="utf-8",
            )
            before_bytes = sample.read_bytes()
            with self.assertRaises(RawIntegrityError) as ctx:
                validate_raw_datasets(tmp_root)
            self.assertIn("SHA256_MISMATCH", str(ctx.exception))
            self.assertEqual(sample.read_bytes(), before_bytes)


if __name__ == "__main__":
    unittest.main()

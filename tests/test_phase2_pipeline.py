import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "data"))

from validate_raw import sha256_file, validate_raw_datasets


class TestPhase2Pipeline(unittest.TestCase):
    def test_processed_manifest_matches_disk_and_raw_unchanged(self):
        raw_report = validate_raw_datasets(ROOT)
        self.assertEqual(raw_report["verified_count"], 13)

        pm_path = ROOT / "data" / "processed" / "PROCESSED_MANIFEST.json"
        self.assertTrue(pm_path.is_file())
        pm = json.loads(pm_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(pm["total_processed_files"], 15)

        for entry in pm["files"]:
            fp = ROOT / entry["processed_file_path"]
            self.assertTrue(fp.is_file(), f"Missing processed file {fp}")
            self.assertEqual(fp.stat().st_size, entry["file_size_bytes"])
            self.assertEqual(sha256_file(fp), entry["sha256"])

    def test_scope_and_prohibited_artifacts_absent(self):
        for forbidden_dir in ("src", "frontend", "dashboard", "database"):
            self.assertFalse((ROOT / forbidden_dir).exists(), f"Forbidden early dir exists: {forbidden_dir}")
        self.assertEqual(list((ROOT / "data" / "synthetic").iterdir()), [ROOT / "data" / "synthetic" / ".gitkeep"])
        self.assertFalse((ROOT / "data" / "raw" / "manual" / "amts_fares_manual.csv").exists())

        reports_expected = [
            "docs/data/PHASE2_CLEANING_METHODOLOGY.md",
            "docs/data/PHASE2_GTFS_CLEANING_REPORT.md",
            "docs/data/PHASE2_METRO_CLEANING_REPORT.md",
            "docs/data/PHASE2_OSM_CLEANING_REPORT.md",
            "docs/data/PHASE2_INTERCHANGE_REPORT.md",
            "docs/data/PHASE2_AUDIT_LOG.md",
        ]
        for rel in reports_expected:
            self.assertTrue((ROOT / rel).is_file(), f"Missing report: {rel}")


if __name__ == "__main__":
    unittest.main()

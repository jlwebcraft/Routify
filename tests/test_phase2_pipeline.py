import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "data"))

import clean_gtfs
import clean_metro
import clean_osm
import validate_interchanges
import validate_raw
from build_processed_manifest import MANIFEST_BUILDER_VERSION, load_script_transformation_version
from validate_raw import sha256_file, validate_raw_datasets


class TestPhase2Pipeline(unittest.TestCase):
    def test_processed_manifest_matches_disk_and_raw_unchanged(self):
        raw_report = validate_raw_datasets(ROOT)
        self.assertEqual(raw_report["verified_count"], 13)

        pm_path = ROOT / "data" / "processed" / "PROCESSED_MANIFEST.json"
        self.assertTrue(pm_path.is_file())
        pm = json.loads(pm_path.read_text(encoding="utf-8"))
        self.assertEqual(pm["total_processed_files"], 33)
        self.assertEqual(len(pm["files"]), 33)

        for entry in pm["files"]:
            fp = ROOT / entry["processed_file_path"]
            self.assertTrue(fp.is_file(), f"Missing processed file {fp}")
            self.assertEqual(fp.stat().st_size, entry["file_size_bytes"])
            self.assertEqual(sha256_file(fp), entry["sha256"])

    def test_processed_manifest_per_script_transformation_versions(self):
        pm = json.loads((ROOT / "data" / "processed" / "PROCESSED_MANIFEST.json").read_text(encoding="utf-8"))
        self.assertEqual(pm.get("manifest_builder_version"), MANIFEST_BUILDER_VERSION)
        self.assertNotIn("transformation_version", pm)

        expected_versions = {
            "scripts/data/clean_gtfs.py": clean_gtfs.TRANSFORMATION_VERSION,
            "scripts/data/clean_metro.py": clean_metro.TRANSFORMATION_VERSION,
            "scripts/data/clean_osm.py": clean_osm.TRANSFORMATION_VERSION,
            "scripts/data/validate_interchanges.py": validate_interchanges.TRANSFORMATION_VERSION,
            "scripts/data/validate_raw.py": validate_raw.TRANSFORMATION_VERSION,
        }

        counts_by_script = {k: 0 for k in expected_versions}
        for entry in pm["files"]:
            rel = entry["processed_file_path"]
            script = entry["transformation_script"]
            ver = entry["transformation_version"]
            self.assertIn(script, expected_versions, f"Unexpected script {script} for {rel}")
            self.assertEqual(ver, expected_versions[script], f"Version mismatch on {rel}: {ver} != {expected_versions[script]}")
            counts_by_script[script] += 1

            # Verify category-to-script assignment
            if rel.startswith("data/processed/gtfs/"):
                self.assertEqual(script, "scripts/data/clean_gtfs.py")
                self.assertNotEqual(ver, "1.0.0")
            elif rel.startswith("data/processed/metro/") or rel == "data/processed/reports/metro_cleaning_report.json":
                self.assertEqual(script, "scripts/data/clean_metro.py")
            elif rel.startswith("data/processed/osm/") or rel in (
                "data/processed/reports/osm_cleaning_report.json",
                "data/processed/reports/osm_transit_duplicates.csv",
            ):
                self.assertEqual(script, "scripts/data/clean_osm.py")
                self.assertNotEqual(ver, "1.0.0")
            elif rel.startswith("data/processed/interchange/") or rel == "data/processed/reports/interchange_validation_report.json":
                self.assertEqual(script, "scripts/data/validate_interchanges.py")
                self.assertNotEqual(ver, "1.0.0")
            elif rel == "data/processed/reports/raw_integrity_report.json":
                self.assertEqual(script, "scripts/data/validate_raw.py")

        # Every script must own at least one processed output
        for script, cnt in counts_by_script.items():
            self.assertGreater(cnt, 0, f"No processed entries mapped to {script}")

        # Missing script or missing constant must fail explicitly rather than defaulting to 1.0.0
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            with self.assertRaises(RuntimeError):
                load_script_transformation_version(td_path / "does_not_exist.py")
            no_ver = td_path / "no_version.py"
            no_ver.write_text("X = 1\n", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                load_script_transformation_version(no_ver)

    def test_scope_and_prohibited_artifacts_absent(self):
        # Phase 3 authorizes database/ and src/routify/db/; later-phase UI dirs remain absent.
        for forbidden_dir in ("frontend", "dashboard"):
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

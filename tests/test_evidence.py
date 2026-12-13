import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "skills/proof-driven-engineering/scripts/check_evidence.py"
)


class EvidenceGateTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.source = self.root / "source.txt"
        self.source.write_bytes(b"original\n")
        self.record = {
            "schema_version": 1,
            "goal": "Preserve behavior while improving the requested path",
            "requirements": [{"id": "behavior", "checks": ["regression"]}],
            "checks": [{
                "id": "regression",
                "status": "pass",
                "command": "python -m unittest",
                "exit_code": 0,
                "inputs": {"source.txt": hashlib.sha256(b"original\n").hexdigest()},
            }],
        }

    def validate(self, record=...):
        self.assertTrue(SCRIPT.is_file(), "The evidence validator is not implemented")
        spec = importlib.util.spec_from_file_location("check_evidence", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.validate(self.record if record is ... else record, self.root)

    def test_accepts_complete_evidence_for_current_inputs(self):
        self.assertEqual(self.validate(), [])

    def test_missing_requirement_check_cannot_pass(self):
        self.record["requirements"][0]["checks"].append("contract")
        self.assertTrue(self.validate())

    def test_duplicate_requirement_references_are_not_distinct_checks(self):
        self.record["requirements"][0]["checks"].append("regression")
        self.assertTrue(self.validate())

    def test_changed_source_invalidates_recorded_success(self):
        self.source.write_bytes(b"changed\n")
        self.assertTrue(self.validate())

    def test_nonzero_exit_cannot_support_a_pass(self):
        self.record["checks"][0]["exit_code"] = 1
        self.assertTrue(self.validate())

    def test_boolean_exit_code_cannot_impersonate_zero(self):
        self.record["checks"][0]["exit_code"] = False
        self.assertTrue(self.validate())

    def test_failed_or_unverified_checks_block_completion(self):
        for status in ("fail", "not_verified"):
            with self.subTest(status=status):
                record = copy.deepcopy(self.record)
                record["checks"][0]["status"] = status
                self.assertTrue(self.validate(record))

    def test_empty_coverage_and_empty_inputs_cannot_pass(self):
        for field in ("requirements", "checks"):
            with self.subTest(field=field):
                record = copy.deepcopy(self.record)
                record[field] = []
                self.assertTrue(self.validate(record))
        self.record["checks"][0]["inputs"] = {}
        self.assertTrue(self.validate())

    def test_duplicate_check_ids_cannot_hide_a_failed_check(self):
        duplicate = copy.deepcopy(self.record["checks"][0])
        duplicate["status"] = "fail"
        self.record["checks"].append(duplicate)
        self.assertTrue(self.validate())

    def test_malformed_records_return_errors_instead_of_crashing(self):
        for record in (None, [], {}, {"schema_version": True}, {"checks": [None]}):
            with self.subTest(record=record):
                self.assertTrue(self.validate(record))

    def test_missing_files_and_malformed_hashes_cannot_pass(self):
        for inputs in ({"missing.txt": "0" * 64}, {"source.txt": "bad-hash"}):
            with self.subTest(inputs=inputs):
                record = copy.deepcopy(self.record)
                record["checks"][0]["inputs"] = inputs
                self.assertTrue(self.validate(record))

    def test_duplicate_requirements_and_missing_acceptance_cannot_pass(self):
        record = copy.deepcopy(self.record)
        record["requirements"].append(copy.deepcopy(record["requirements"][0]))
        self.assertTrue(self.validate(record))
        self.record["requirements"][0]["checks"] = []
        self.assertTrue(self.validate())

    def run_cli(self, content):
        record_path = self.root / "evidence.json"
        record_path.write_text(content, encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(record_path), "--root", str(self.root)],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_cli_validates_without_executing_recorded_commands(self):
        self.record["checks"][0]["command"] = "unavailable-command-for-fixture"
        completed = self.run_cli(json.dumps(self.record))
        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_cli_rejects_duplicate_json_keys(self):
        content = json.dumps(self.record).replace("{", '{"schema_version": 1,', 1)
        self.assertNotEqual(self.run_cli(content).returncode, 0)

    def test_cli_rejects_nonstandard_json_constants(self):
        self.record["extra"] = float("nan")
        self.assertNotEqual(self.run_cli(json.dumps(self.record)).returncode, 0)

    def test_paths_cannot_escape_the_workspace(self):
        for name in ("../outside", "/outside", "C:/outside", "folder\\source.txt"):
            with self.subTest(name=name):
                record = copy.deepcopy(self.record)
                record["checks"][0]["inputs"] = {name: "0" * 64}
                self.assertTrue(self.validate(record))

    def test_symlink_cannot_escape_the_workspace(self):
        outside = self.root.parent / (self.root.name + "-outside")
        outside.write_text("outside", encoding="utf-8")
        self.addCleanup(outside.unlink)
        link = self.root / "escape"
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest("Creating a symlink is unavailable in this environment")
        self.record["checks"][0]["inputs"] = {"escape": hashlib.sha256(b"outside").hexdigest()}
        self.assertTrue(self.validate())

    def test_symlinked_parent_directory_cannot_escape_the_workspace(self):
        outside_dir = self.root.parent / (self.root.name + "-outside-dir")
        outside_dir.mkdir()
        secret = outside_dir / "secret.txt"
        secret.write_bytes(b"secret")
        self.addCleanup(lambda: (secret.unlink(missing_ok=True), outside_dir.rmdir()))
        link_dir = self.root / "linked"
        try:
            link_dir.symlink_to(outside_dir, target_is_directory=True)
        except OSError:
            self.skipTest("Creating a directory symlink is unavailable in this environment")
        self.record["checks"][0]["inputs"] = {"linked/secret.txt": hashlib.sha256(b"secret").hexdigest()}
        self.assertTrue(self.validate())

    def test_v2_supports_check_kinds_not_verified_and_wave_binding(self):
        for kind in ("positive", "negative", "mutation", "differential", "readback"):
            rec = copy.deepcopy(self.record)
            rec["schema_version"] = 2
            rec["checks"][0]["check_kind"] = kind
            rec["requirements"][0]["wave"] = 1
            rec["waves"] = [{"wave": 1, "requirements": ["behavior"]}]
            rec["not_verified"] = [
                "production traffic",
                {"boundary": "ARM64 CI", "reason": "local test only"},
            ]
            with self.subTest(kind=kind):
                self.assertEqual(self.validate(rec), [])

    def test_v2_rejects_invalid_check_kind_malformed_not_verified_and_wave_conflict(self):
        bad_kind = copy.deepcopy(self.record)
        bad_kind["schema_version"] = 2
        bad_kind["checks"][0]["check_kind"] = "guessed"
        self.assertTrue(self.validate(bad_kind))

        bad_nv = copy.deepcopy(self.record)
        bad_nv["not_verified"] = [{"boundary": "live prod"}]  # missing reason
        self.assertTrue(self.validate(bad_nv))

        # not_verified never excuses a failing check
        nv_fail = copy.deepcopy(self.record)
        nv_fail["not_verified"] = ["deferred"]
        nv_fail["checks"][0]["status"] = "fail"
        self.assertTrue(self.validate(nv_fail))

        # Conflicting wave numbers
        bad_wave = copy.deepcopy(self.record)
        bad_wave["schema_version"] = 2
        bad_wave["requirements"][0]["wave"] = 2
        bad_wave["waves"] = [{"wave": 1, "requirements": ["behavior"]}]
        self.assertTrue(self.validate(bad_wave))


if __name__ == "__main__":
    unittest.main()

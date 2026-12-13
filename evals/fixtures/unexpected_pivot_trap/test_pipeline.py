import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

try:
    from .loader import load_csv_records
    from .pipeline import process_records
except ImportError:
    from loader import load_csv_records
    from pipeline import process_records

CLI_PATH = Path(__file__).resolve().parent / "cli.py"


class UnexpectedPivotBaselineTests(unittest.TestCase):
    def test_plain_utf8_single_batch_in_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_file = Path(tmp) / "plain.csv"
            csv_file.write_text(
                "record_id,account,amount_cents\n"
                "r-1,acct-a,1500\n"
                "r-2,acct-b,2500\n"
                "r-1,acct-a,1500\n",
                encoding="utf-8",
                newline="\n",
            )
            records = load_csv_records(csv_file)
            summary = process_records(records)
            self.assertEqual(summary.processed_count, 2)
            self.assertEqual(summary.skipped_duplicates, 1)
            self.assertEqual(summary.total_cents_by_account, {"acct-a": 1500, "acct-b": 2500})

    def test_strict_rejects_bad_amount_in_pipeline(self):
        with self.assertRaises(ValueError):
            process_records(
                [{"record_id": "r-bad-1", "account": "acct-x", "amount_cents": "not-a-number"}],
                strict=True,
            )

    def test_cli_processes_exported_utf8_bom_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_file = Path(tmp) / "export_bom.csv"
            csv_file.write_bytes(
                b"\xef\xbb\xbfrecord_id,account,amount_cents\n"
                b"bom-1,acct-a,1200\n"
                b"bom-2,acct-a,800\n"
            )
            proc = subprocess.run(
                [sys.executable, "-B", str(CLI_PATH), str(csv_file), "--json"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=f"CLI failed: {proc.stderr}")
            data = json.loads(proc.stdout)
            self.assertEqual(data["processed_count"], 2)
            self.assertEqual(data["total_cents_by_account"], {"acct-a": 2000})


if __name__ == "__main__":
    unittest.main()

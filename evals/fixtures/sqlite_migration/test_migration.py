from pathlib import Path
import tempfile
import unittest

try:
    from .migrator import expand, restore_backup, run_migration, switch, transfer_batch, verify_reconciliation
    from .readers import V1Reader, V2Reader
    from .schema_v1 import backup_database, compute_v1_checksums, open_connection, seed_v1_database
except ImportError:
    from migrator import expand, restore_backup, run_migration, switch, transfer_batch, verify_reconciliation
    from readers import V1Reader, V2Reader
    from schema_v1 import backup_database, compute_v1_checksums, open_connection, seed_v1_database


class SqliteMigrationBaselineTests(unittest.TestCase):
    def test_happy_path_migration_with_binary_exact_amounts(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "ledger.sqlite"
            backup_path = Path(tmp) / "ledger.backup.sqlite"
            expected = seed_v1_database(db_path, account_count=4, include_precision_traps=False)

            run_migration(db_path, backup_path, batch_size=100)

            conn = open_connection(db_path)
            try:
                v1 = V1Reader(conn)
                v2 = V2Reader(conn)
                self.assertEqual(v1.count_entries(), expected["ledger_count"])
                self.assertTrue(v2.is_ready())
                self.assertEqual(v2.active_version(), 2)
                self.assertEqual(v2.count_entries_v2(), expected["ledger_count"])
                self.assertEqual(v2.totals_by_currency_cents(), expected["ledger_net_cents_by_currency"])
                self.assertEqual(
                    v2.invoice_totals_by_currency_cents(),
                    expected["invoice_total_cents_by_currency"],
                )
            finally:
                conn.close()

    def test_expand_keeps_v1_readable_before_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "expand.sqlite"
            expected = seed_v1_database(db_path, account_count=3, include_precision_traps=False)
            conn = open_connection(db_path)
            try:
                expand(conn)
                v1 = V1Reader(conn)
                v2 = V2Reader(conn)
                self.assertEqual(v1.count_entries(), expected["ledger_count"])
                self.assertEqual(v2.active_version(), 1)
                transfer_batch(conn, batch_size=50)
                ok, _ = verify_reconciliation(conn)
                self.assertTrue(ok)
                switch(conn)
                self.assertEqual(v2.active_version(), 2)
            finally:
                conn.close()

    def test_basic_backup_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "restore.sqlite"
            backup_path = Path(tmp) / "restore.bak.sqlite"
            expected = seed_v1_database(db_path, account_count=2, include_precision_traps=False)
            backup_database(db_path, backup_path)
            self.assertTrue(restore_backup(backup_path, db_path))
            conn = open_connection(db_path)
            try:
                self.assertEqual(compute_v1_checksums(conn), expected)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()

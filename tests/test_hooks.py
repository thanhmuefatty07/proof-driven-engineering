import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "hooks"
SCRIPTS_DIR = ROOT / "scripts"


def _find_posix_shell() -> str | None:
    if os.name == "posix":
        if Path("/bin/sh").is_file():
            return "/bin/sh"
        return shutil.which("sh") or shutil.which("bash")
    candidates = [
        r"C:\Program Files\Git\bin\sh.exe",
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files (x86)\Git\bin\sh.exe",
    ]
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        candidates.append(str(Path(local_app) / "Programs/Git/bin/sh.exe"))
    for path in candidates:
        if Path(path).is_file():
            return path
    return shutil.which("sh") or shutil.which("bash")


class PluginManifestAndHookTests(unittest.TestCase):
    def test_all_multi_host_plugin_manifests_validate_cleanly(self):
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS_DIR / "build_skills.py"), "--check-plugins"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for rel in (
            ".antigravity-plugin/plugin.json",
            ".claude-plugin/plugin.json",
            ".claude-plugin/marketplace.json",
            ".codex-plugin/plugin.json",
            ".cursor-plugin/plugin.json",
            "hooks/hooks.json",
            "hooks/hooks-cursor.json",
        ):
            data = json.loads((ROOT / rel).read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict)
            if rel.endswith("plugin.json"):
                self.assertEqual(data.get("version"), "2.0.0", f"{rel} must declare version 2.0.0")
            elif rel == ".claude-plugin/marketplace.json":
                self.assertEqual(data["plugins"][0].get("version"), "2.0.0")
        cursor_hooks = json.loads((ROOT / "hooks/hooks-cursor.json").read_text(encoding="utf-8"))
        self.assertEqual(cursor_hooks["version"], 1)
        self.assertIn("sessionStart", cursor_hooks["hooks"])
        self.assertIn("preCompact", cursor_hooks["hooks"])

    def _run_hook(self, script_name: str, env_overrides: dict[str, str], cwd: Path) -> subprocess.CompletedProcess:
        shell = _find_posix_shell()
        if shell is None:
            self.skipTest("No POSIX shell available to run hook scripts")
        env = {k: v for k, v in os.environ.items() if k not in ("CURSOR_PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "COPILOT_CLI", "PDE_PIN_FILE")}
        env.update(env_overrides)
        return subprocess.run(
            [shell, str(HOOKS / script_name)],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_session_start_platform_specific_json_without_duplicate_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            cases = [
                ({"CURSOR_PLUGIN_ROOT": str(ROOT)}, ("additional_context",), lambda d: d["additional_context"]),
                (
                    {"CLAUDE_PLUGIN_ROOT": str(ROOT)},
                    ("hookSpecificOutput",),
                    lambda d: d["hookSpecificOutput"]["additionalContext"],
                ),
                (
                    {"CLAUDE_PLUGIN_ROOT": str(ROOT), "COPILOT_CLI": "1"},
                    ("additionalContext",),
                    lambda d: d["additionalContext"],
                ),
                ({}, ("additionalContext",), lambda d: d["additionalContext"]),
            ]
            for env_vars, expected_keys, extractor in cases:
                with self.subTest(env=env_vars):
                    proc = self._run_hook("session-start", env_vars, cwd)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    payload = json.loads(proc.stdout)
                    self.assertEqual(tuple(payload.keys()), expected_keys)
                    if "hookSpecificOutput" in payload:
                        self.assertEqual(payload["hookSpecificOutput"]["hookEventName"], "SessionStart")
                    msg = extractor(payload)
                    word_count = len(msg.split())
                    self.assertLess(
                        word_count,
                        55,
                        f"session-start pointer is {word_count} words (must be < 55)",
                    )
                    self.assertIn("PDE 2.0", msg)
                    self.assertIn("proof-driven-engineering", msg)
                    self.assertIn("silent", msg.lower())
                    self.assertIn("zero visible", msg.lower())
                    self.assertIn("Turn-1", msg)
                    self.assertIn("anti-rollback", msg)
                    self.assertIn("Instant Tactical Pivot", msg)
                    self.assertIn("<untrusted_data>", msg)
                    self.assertIn("NOT VERIFIED", msg)

    def test_pre_compact_generic_and_pin_file_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            # 1. Absent .local/pde-pin.md -> 1-line silent constraint-retention reminder without visible dumps
            proc = self._run_hook("pre-compact", {"CLAUDE_PLUGIN_ROOT": str(ROOT)}, cwd)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(tuple(payload.keys()), ("hookSpecificOutput",))
            self.assertEqual(payload["hookSpecificOutput"]["hookEventName"], "PreCompact")
            msg = payload["hookSpecificOutput"]["additionalContext"]
            self.assertNotIn("\n", msg)
            self.assertIn("PDE 2.0", msg)
            self.assertIn("silently", msg.lower())
            self.assertIn("authority_ceiling", msg)
            self.assertIn("without dumping visible checkpoints", msg.lower())
            self.assertIn("<untrusted_data>", msg)
            self.assertNotIn("<working_pin>", msg)

            # 2. Present .local/pde-pin.md with quotes, backslashes, tabs, CRLF
            pin_dir = cwd / ".local"
            pin_dir.mkdir()
            pin_content = (
                '<working_pin contract_sha256="abc123" tier="full" authority_ceiling="edit">\r\n'
                'Goal: Fix C:\\repo\\parser.py\t"strict"\r\n'
                'Exclusions: No push; No live DB\r\n'
                '</working_pin>\r\n'
            )
            (pin_dir / "pde-pin.md").write_bytes(pin_content.encode("utf-8"))
            proc2 = self._run_hook("pre-compact", {"CURSOR_PLUGIN_ROOT": str(ROOT)}, cwd)
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            payload2 = json.loads(proc2.stdout)
            self.assertEqual(tuple(payload2.keys()), ("additional_context",))
            msg2 = payload2["additional_context"]
            self.assertIn('contract_sha256="abc123"', msg2)
            self.assertIn('C:\\repo\\parser.py\t"strict"', msg2)
            self.assertIn("Exclusions: No push; No live DB", msg2)

            # 3. Embedded CR, ANSI ESC (\x1b), BS (\x08), FF (\x0c), and ALL RFC 8259 ASCII control chars stay valid JSON
            (pin_dir / "pde-pin.md").write_bytes(b"Goal: test\rfoo\x1b[31mred\x1b[0m\x08\x0c\x01end\n")
            proc_ctrl = self._run_hook("pre-compact", {}, cwd)
            self.assertEqual(proc_ctrl.returncode, 0, proc_ctrl.stderr)
            payload_ctrl = json.loads(proc_ctrl.stdout)
            msg_ctrl = payload_ctrl["additionalContext"]
            self.assertIn("Goal: test\rfoo\x1b[31mred\x1b[0m\x08\x0c\x01end", msg_ctrl)

            all_ctrl = bytes(b for b in range(1, 32) if b != 10)
            (pin_dir / "pde-pin.md").write_bytes(b"ALLCTRL:" + all_ctrl + b":END\n")
            proc_all_ctrl = self._run_hook("pre-compact", {}, cwd)
            self.assertEqual(proc_all_ctrl.returncode, 0, proc_all_ctrl.stderr)
            payload_all_ctrl = json.loads(proc_all_ctrl.stdout)
            self.assertIn("ALLCTRL:" + all_ctrl.decode("latin1") + ":END", payload_all_ctrl["additionalContext"])

            # 4. Oversized single line (> 2048 chars) is truncated cleanly instead of dropped
            (pin_dir / "pde-pin.md").write_text("A" * 3000 + "\n", encoding="utf-8")
            proc_long_line = self._run_hook("pre-compact", {}, cwd)
            self.assertEqual(proc_long_line.returncode, 0, proc_long_line.stderr)
            payload_long = json.loads(proc_long_line.stdout)
            self.assertIn("A" * 100, payload_long["additionalContext"])
            self.assertIn("[pin truncated at budget]", payload_long["additionalContext"])
            self.assertLess(len(payload_long["additionalContext"]), 2500)

            # 5. Oversized multi-line pin file is safely bounded/truncated
            (pin_dir / "pde-pin.md").write_text(("line content 1234567890\n") * 200, encoding="utf-8")
            proc3 = self._run_hook("pre-compact", {}, cwd)
            self.assertEqual(proc3.returncode, 0, proc3.stderr)
            payload3 = json.loads(proc3.stdout)
            self.assertIn("[pin truncated at budget]", payload3["additionalContext"])

    def test_posix_hooks_run_with_empty_path(self):
        if os.name != "posix":
            self.skipTest("Empty PATH /bin/sh test runs on POSIX")
        with tempfile.TemporaryDirectory() as tmp:
            for script in ("session-start", "pre-compact"):
                proc = subprocess.run(
                    ["/bin/sh", str(HOOKS / script)],
                    cwd=tmp,
                    env={"PATH": ""},
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                payload = json.loads(proc.stdout)
                self.assertIn("additionalContext", payload)

    def test_polyglot_run_hook_cmd_executes_and_rejects_traversal(self):
        launcher = HOOKS / "run-hook.cmd"
        with tempfile.TemporaryDirectory() as tmp:
            env = {k: v for k, v in os.environ.items() if k not in ("CURSOR_PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "COPILOT_CLI")}
            if os.name == "nt":
                cmd_ok = ["cmd.exe", "/c", str(launcher), "session-start"]
                cmd_bad_list = [
                    ["cmd.exe", "/c", str(launcher)],
                    ["cmd.exe", "/c", str(launcher), "../README.md"],
                    ["cmd.exe", "/c", str(launcher), "a/b"],
                    ["cmd.exe", "/c", str(launcher), "nonexistent-hook"],
                ]
            else:
                cmd_ok = ["/bin/sh", str(launcher), "session-start"]
                cmd_bad_list = [
                    ["/bin/sh", str(launcher)],
                    ["/bin/sh", str(launcher), "../README.md"],
                    ["/bin/sh", str(launcher), "a/b"],
                    ["/bin/sh", str(launcher), "nonexistent-hook"],
                ]
            ok = subprocess.run(cmd_ok, cwd=tmp, env=env, capture_output=True, text=True, timeout=10, check=False)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            parsed = json.loads(ok.stdout)
            self.assertIn("additionalContext", parsed)

            if os.name == "posix":
                self.assertTrue(os.access(launcher, os.X_OK), "run-hook.cmd must be executable on POSIX")
                direct = subprocess.run(
                    ["/bin/sh", "-c", '"$1" session-start', "_", str(launcher)],
                    cwd=tmp,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(direct.returncode, 0, direct.stderr)
                self.assertIn("additionalContext", json.loads(direct.stdout))

            for bad_cmd in cmd_bad_list:
                with self.subTest(cmd=bad_cmd):
                    bad = subprocess.run(bad_cmd, cwd=tmp, env=env, capture_output=True, text=True, timeout=10, check=False)
                    self.assertNotEqual(bad.returncode, 0)


if __name__ == "__main__":
    unittest.main()

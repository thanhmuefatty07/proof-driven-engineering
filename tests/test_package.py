import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/proof-driven-engineering"


class PackageTests(unittest.TestCase):
    def test_manifest_can_be_loaded_by_a_skill_consumer(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        _, frontmatter, body = text.split("---", 2)
        metadata = yaml.safe_load(frontmatter)
        self.assertEqual(metadata["name"], SKILL.name)
        self.assertIsInstance(metadata["description"], str)
        self.assertTrue(0 < len(metadata["description"]) <= 1024)
        self.assertTrue(body.strip())

    def test_ui_metadata_enables_automatic_discovery(self):
        metadata = yaml.safe_load((SKILL / "agents/openai.yaml").read_text(encoding="utf-8"))
        self.assertIs(metadata["policy"]["allow_implicit_invocation"], True)
        interface = metadata["interface"]
        self.assertTrue(25 <= len(interface["short_description"]) <= 64)
        self.assertIn("$" + SKILL.name, interface["default_prompt"])

    def test_local_references_resolve_within_the_distribution(self):
        for source in ROOT.rglob("*.md"):
            if any(part in {".git", ".local", ".agents"} for part in source.parts):
                continue
            for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", source.read_text(encoding="utf-8")):
                if "://" in target or target.startswith("#"):
                    continue
                with self.subTest(source=source.relative_to(ROOT), target=target):
                    path = (source.parent / target.split("#", 1)[0]).resolve()
                    self.assertTrue(path.is_relative_to(ROOT))
                    self.assertTrue(path.exists())

    def test_distribution_and_specialists_execute_without_the_checkout(self):
        routes = {
            "research": "read", "diagnose": "read", "design": "read", "implement": "edit",
            "migrate": "edit", "optimize": "read", "test": "read", "review": "read",
            "operate": "operate", "release": "publish",
        }
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            builder = [sys.executable, str(ROOT / "scripts/build_skills.py")]

            def run(*args):
                return subprocess.run(args, cwd=dest, capture_output=True, timeout=15)

            self.assertEqual(run(*builder, "one", "--zip").returncode, 0)
            self.assertEqual(run(*builder, "one", "--zip").returncode, 1)
            with zipfile.ZipFile(dest / "one" / (SKILL.name + ".zip")) as archive:
                expected = {p.relative_to(SKILL.parent).as_posix(): p.read_bytes()
                            for p in SKILL.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                            and p.suffix in (".md", ".py", ".yaml")}
                self.assertEqual(set(archive.namelist()), set(expected))
                for path, data in expected.items():
                    self.assertEqual(archive.read(path), data)

            self.assertEqual(run(*builder, "split", "--split").returncode, 0)
            self.assertEqual({p.name for p in (dest / "split").iterdir()}, {"pde-" + k for k in routes})
            for intent, effect in routes.items():
                folder = dest / "split" / ("pde-" + intent)
                main = (folder / "SKILL.md").read_text(encoding="utf-8")
                meta = yaml.safe_load(main.split("---", 2)[1])
                ui = yaml.safe_load((folder / "agents/openai.yaml").read_text(encoding="utf-8"))
                self.assertEqual(meta["name"], folder.name)
                self.assertIn("$" + folder.name, ui["interface"]["default_prompt"])
                step = dict(id="R1", source="user", target="local package", need="verify delivery",
                            accept="matching file hashes", intent=intent, effect=effect, checks=["files"],
                            boundaries=["dependency", "security", "data", "systems", "ui", "continuity"])
                brief = dict(schema_version=1, goal="Verify installed workflow", constraints=[], requirements=[step])
                (dest / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
                proc = run(sys.executable, "-B", folder / "scripts/task_contract.py", "brief.json")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                procedures = [p.text for p in ET.fromstring(proc.stdout).iter("procedure")]
                self.assertEqual(len(set(procedures)), len(procedures))
                self.assertIn(f"[{intent}]({procedures[0]})", main)
                for path in procedures:
                    self.assertTrue((folder / path).is_file())

    def test_installer_scopes_mutations_and_refuses_customized_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = home / ".gemini/config/skills" / SKILL.name
            args = [sys.executable, "-B", str(ROOT / "scripts/update_local.py"), "antigravity"]

            def run(*options):
                env = dict(os.environ, USERPROFILE=tmp, HOME=tmp)
                return subprocess.run([*args, *options], env=env, cwd=tmp, capture_output=True, timeout=15)

            self.assertEqual(run().returncode, 0)
            self.assertFalse(target.exists())
            self.assertEqual(run("--apply").returncode, 0)
            self.assertEqual((target / "SKILL.md").read_bytes(), (SKILL / "SKILL.md").read_bytes())
            self.assertFalse((home / ".agents").exists())
            self.assertEqual(run("--apply").returncode, 0)
            (target / "agents/openai.yaml").write_bytes(b"local customization")
            self.assertEqual(run("--apply").returncode, 1)
            self.assertEqual((target / "agents/openai.yaml").read_bytes(), b"local customization")

    def test_behavioral_evals_have_observable_acceptance(self):
        cases = json.loads((ROOT / "evals/cases.json").read_text(encoding="utf-8"))
        ids = [case["id"] for case in cases]
        self.assertEqual(len(ids), len(set(ids)))
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertTrue(case["prompt"].strip())
                self.assertTrue(case["must_pass"])
                self.assertTrue(case["must_not"])

    def test_fixture_and_oracle_paths_resolve_within_evaluation_suite(self):
        root = ROOT / "evals"
        cases = json.loads((root / "cases.json").read_text(encoding="utf-8"))
        for case in cases:
            for key in ("fixture", "oracle"):
                if key not in case:
                    continue
                with self.subTest(case=case["id"], key=key):
                    path = (root / case[key]).resolve()
                    self.assertTrue(path.is_relative_to(root))
                    self.assertTrue(path.is_file() if key == "oracle" else path.is_dir())


if __name__ == "__main__":
    unittest.main()

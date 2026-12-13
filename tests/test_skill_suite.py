import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / "skills"
ROUTER_SKILL = "proof-driven-engineering"
SPECIALIST_SKILLS = (
    "pde-research",
    "pde-design",
    "pde-plan",
    "pde-implement",
    "pde-diagnose",
    "pde-test",
    "pde-review",
    "pde-optimize",
    "pde-systems",
    "pde-security",
    "pde-ui",
    "pde-migrate",
    "pde-operate",
    "pde-release",
    "pde-verify",
)
ALL_SKILLS = (ROUTER_SKILL, *SPECIALIST_SKILLS)

WORKFLOW_SUMMARY_ANTIPATTERNS = (
    re.compile(r"\bstep\s+1\b", re.IGNORECASE),
    re.compile(r"\bphase\s+1\b", re.IGNORECASE),
    re.compile(r"\bfirst\b.+\bthen\b.+\bfinally\b", re.IGNORECASE),
)
NEGATIVE_EXCLUSION_PATTERN = re.compile(
    r"\b(?:do not use|skip|defer|not for)\b", re.IGNORECASE
)


def _split_frontmatter(text: str) -> tuple[dict, str]:
    self_parts = text.split("---", 2)
    if len(self_parts) != 3 or self_parts[0].strip():
        raise ValueError("Missing YAML frontmatter delimiters")
    return yaml.safe_load(self_parts[1]), self_parts[2]


class SkillSuiteValidationTests(unittest.TestCase):
    def test_all_16_skills_exist_and_satisfy_sdo_and_size_budgets(self):
        discovery_lines: list[str] = []
        for skill_name in ALL_SKILLS:
            skill_dir = SKILLS_DIR / skill_name
            skill_md = skill_dir / "SKILL.md"
            openai_yaml = skill_dir / "agents/openai.yaml"
            with self.subTest(skill=skill_name):
                self.assertTrue(skill_dir.is_dir(), f"Missing skill dir: {skill_name}")
                self.assertTrue(skill_md.is_file(), f"Missing SKILL.md in {skill_name}")
                self.assertTrue(openai_yaml.is_file(), f"Missing agents/openai.yaml in {skill_name}")

                raw_bytes = skill_md.read_bytes()
                self.assertNotIn(b"\r\n", raw_bytes, f"{skill_name}/SKILL.md contains CRLF")
                raw_text = raw_bytes.decode("utf-8")
                meta, body = _split_frontmatter(raw_text)

                self.assertEqual(meta.get("name"), skill_name)
                self.assertEqual(meta.get("license"), "MIT")
                self.assertEqual(meta.get("metadata", {}).get("version"), "2.0.0")

                desc = meta.get("description")
                self.assertIsInstance(desc, str)
                self.assertTrue(
                    desc.startswith("Use when "),
                    f"{skill_name}: description must start with 'Use when ': {desc!r}",
                )
                self.assertIsNotNone(
                    NEGATIVE_EXCLUSION_PATTERN.search(desc),
                    f"{skill_name}: description must include an explicit negative exclusion: {desc!r}",
                )
                for pattern in WORKFLOW_SUMMARY_ANTIPATTERNS:
                    self.assertIsNone(
                        pattern.search(desc),
                        f"{skill_name}: description contains workflow-summary anti-pattern: {desc!r}",
                    )

                if skill_name == ROUTER_SKILL:
                    self.assertTrue(
                        0 < len(desc) <= 195,
                        f"{skill_name}: description len={len(desc)} > 195",
                    )
                    total_words = len(raw_text.split())
                    self.assertLess(
                        total_words,
                        320,
                        f"Router SKILL.md has {total_words} words (must be < 320)",
                    )
                    self.assertLessEqual(
                        len(raw_bytes),
                        2400,
                        f"Router SKILL.md is {len(raw_bytes)} bytes (must be <= 2,400)",
                    )
                else:
                    self.assertTrue(
                        0 < len(desc) <= 170,
                        f"{skill_name}: description len={len(desc)} > 170",
                    )
                    self.assertTrue(
                        1800 <= len(raw_bytes) <= 3800,
                        f"{skill_name}: specialist SKILL.md is {len(raw_bytes)} bytes (must be in [1,800, 3,800])",
                    )

                discovery_lines.append(f"{skill_name}: {desc}")

                openai_bytes = openai_yaml.read_bytes()
                self.assertNotIn(b"\r\n", openai_bytes, f"{skill_name}/agents/openai.yaml contains CRLF")
                ui = yaml.safe_load(openai_bytes.decode("utf-8"))
                self.assertIs(ui["policy"]["allow_implicit_invocation"], True)
                short_desc = ui["interface"]["short_description"]
                self.assertTrue(
                    25 <= len(short_desc) <= 64,
                    f"{skill_name}: short_description length {len(short_desc)} not in [25, 64]",
                )
                self.assertIn(f"${skill_name}", ui["interface"]["default_prompt"])

        discovery_chars = len("\n".join(discovery_lines))
        self.assertLessEqual(
            discovery_chars,
            2750,
            f"Total 16-skill startup discovery metadata is {discovery_chars} chars (must be <= 2,750)",
        )

    def test_zero_crlf_across_all_skill_files(self):
        for skill_name in ALL_SKILLS:
            skill_dir = (SKILLS_DIR / skill_name).resolve()
            for item in sorted(skill_dir.rglob("*")):
                if not item.is_file() or "__pycache__" in item.parts or item.suffix == ".pyc":
                    continue
                with self.subTest(file=item.relative_to(SKILLS_DIR).as_posix()):
                    self.assertNotIn(b"\r\n", item.read_bytes(), f"{item} contains CRLF")

    def test_every_skill_local_markdown_links_stay_inside_its_own_directory(self):
        for skill_name in ALL_SKILLS:
            skill_dir = (SKILLS_DIR / skill_name).resolve()
            for md_file in skill_dir.rglob("*.md"):
                content = md_file.read_text(encoding="utf-8")
                for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", content):
                    if "://" in target or target.startswith("#"):
                        continue
                    with self.subTest(skill=skill_name, file=md_file.relative_to(skill_dir).as_posix(), target=target):
                        resolved = (md_file.parent / target.split("#", 1)[0]).resolve()
                        self.assertTrue(
                            resolved.is_relative_to(skill_dir),
                            f"{skill_name}: link {target!r} escapes skill directory",
                        )
                        self.assertTrue(resolved.exists(), f"{skill_name}: broken link {target!r}")

    def test_standalone_zip_internal_links_resolve_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            proc = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/build_skills.py"), str(dest / "out"), "--zip"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            extracted = dest / "extracted"
            with zipfile.ZipFile(dest / "out/proof-driven-engineering.zip") as zf:
                zf.extractall(extracted)
            bundle_root = (extracted / "proof-driven-engineering").resolve()
            for md_file in bundle_root.rglob("*.md"):
                for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", md_file.read_text(encoding="utf-8")):
                    if "://" in target or target.startswith("#"):
                        continue
                    with self.subTest(file=md_file.relative_to(bundle_root).as_posix(), target=target):
                        resolved = (md_file.parent / target.split("#", 1)[0]).resolve()
                        self.assertTrue(resolved.is_relative_to(bundle_root))
                        self.assertTrue(resolved.exists())


if __name__ == "__main__":
    unittest.main()

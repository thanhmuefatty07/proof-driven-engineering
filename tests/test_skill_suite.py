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
    "pde-check-skill",
)
ALL_SKILLS = (ROUTER_SKILL, *SPECIALIST_SKILLS)

AUTO_SKILLS = frozenset(ALL_SKILLS)
MANUAL_SKILLS = frozenset()

WORKFLOW_SUMMARY_ANTIPATTERNS = (
    re.compile(r"\bstep\s+1\b", re.IGNORECASE),
    re.compile(r"\bphase\s+1\b", re.IGNORECASE),
    re.compile(r"\bfirst\b.+\bthen\b.+\bfinally\b", re.IGNORECASE),
)
NEGATIVE_EXCLUSION_PATTERN = re.compile(
    r"\b(?:do not|skip|defer|not for)\b", re.IGNORECASE
)


def _split_frontmatter(text: str) -> tuple[dict, str]:
    self_parts = text.split("---", 2)
    if len(self_parts) != 3 or self_parts[0].strip():
        raise ValueError("Missing YAML frontmatter delimiters")
    return yaml.safe_load(self_parts[1]), self_parts[2]


class SkillSuiteValidationTests(unittest.TestCase):
    def test_all_17_skills_exist_and_satisfy_tiered_sdo_and_size_budgets(self):
        auto_lines: list[str] = []
        all_lines: list[str] = []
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
                self.assertEqual(meta.get("metadata", {}).get("version"), "3.0.0")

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
                self.assertTrue(
                    0 < len(desc) <= 130,
                    f"{skill_name}: description len={len(desc)} > 130 (Codex cap <= 1024)",
                )

                is_manual = skill_name in MANUAL_SKILLS
                if is_manual:
                    self.assertIs(meta.get("disable-model-invocation"), True, f"{skill_name} must be manual")
                else:
                    self.assertFalse(meta.get("disable-model-invocation", False), f"{skill_name} must be auto")
                    auto_lines.append(f"{skill_name}: {desc}")
                all_lines.append(f"{skill_name}: {desc}")

                if skill_name == ROUTER_SKILL:
                    total_words = len(raw_text.split())
                    self.assertLessEqual(
                        total_words,
                        520,
                        f"Router SKILL.md has {total_words} words (must be <= 520)",
                    )
                    self.assertLessEqual(
                        len(raw_bytes),
                        3800,
                        f"Router SKILL.md is {len(raw_bytes)} bytes (must be <= 3,800)",
                    )
                else:
                    self.assertTrue(
                        2000 <= len(raw_bytes) <= 4800,
                        f"{skill_name}: specialist SKILL.md is {len(raw_bytes)} bytes (must be in [2,000, 4,800])",
                    )
                self.assertTrue(body.strip())

                openai_bytes = openai_yaml.read_bytes()
                self.assertNotIn(b"\r\n", openai_bytes, f"{skill_name}/agents/openai.yaml contains CRLF")
                ui = yaml.safe_load(openai_bytes.decode("utf-8"))
                self.assertIs(ui["policy"]["allow_implicit_invocation"], not is_manual)
                short_desc = ui["interface"]["short_description"]
                self.assertTrue(
                    25 <= len(short_desc) <= 64,
                    f"{skill_name}: short_description length {len(short_desc)} not in [25, 64]",
                )
                self.assertIn(f"${skill_name}", ui["interface"]["default_prompt"])

        self.assertEqual(len(AUTO_SKILLS), 17)
        self.assertEqual(len(MANUAL_SKILLS), 0)
        auto_chars = len("\n".join(auto_lines))
        all_chars = len("\n".join(all_lines))
        self.assertLessEqual(
            auto_chars,
            2200,
            f"Auto-discoverable 17-skill metadata is {auto_chars} chars (must be <= 2,200)",
        )
        self.assertLessEqual(
            all_chars,
            2200,
            f"All 17-skill startup metadata is {all_chars} chars (must be <= 2,200)",
        )

    def test_zero_nested_agent_instruction_files_in_skills(self):
        for forbidden in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            hits = [p.relative_to(SKILLS_DIR).as_posix() for p in SKILLS_DIR.rglob(forbidden)]
            self.assertEqual(hits, [], f"Forbidden nested agent file(s) inside skills/: {hits}")

    def test_compressed_cold_references_have_signals_and_slice_under_6kb(self):
        ref_files = sorted(SKILLS_DIR.glob("*/references/*.md"))
        self.assertEqual(len(ref_files), 14, f"Expected 14 cold references, found {len(ref_files)}")
        total_bytes = sum(p.stat().st_size for p in ref_files)
        self.assertLessEqual(total_bytes, 80000, f"Cold refs total {total_bytes} B > 80,000 B")

        recon_script = SKILLS_DIR / ROUTER_SKILL / "scripts/pde_recon.py"
        seen_ref_dirs = set()
        for rf in ref_files:
            raw = rf.read_bytes()
            self.assertNotIn(b"\r\n", raw, f"CRLF in {rf}")
            text = raw.decode("utf-8")
            # Strip fenced code blocks so template headings inside ```markdown blocks aren't treated as doc sections
            unfenced_lines: list[str] = []
            in_fence = False
            for ln in text.splitlines():
                if ln.lstrip().startswith("```"):
                    in_fence = not in_fence
                    continue
                if not in_fence:
                    unfenced_lines.append(ln)
            sections = re.split(r"(?m)^## ", "\n".join(unfenced_lines))[1:]
            self.assertTrue(sections, f"No ## sections found in {rf}")
            for sec in sections:
                head_lines = "\n".join(sec.splitlines()[:8])
                with self.subTest(ref=rf.relative_to(SKILLS_DIR).as_posix(), heading=sec.splitlines()[0]):
                    self.assertRegex(head_lines, re.compile(r"Signals?:", re.IGNORECASE))
            seen_ref_dirs.add(rf.parent)

        for rdir in sorted(seen_ref_dirs):
            with self.subTest(refs_dir=rdir.relative_to(SKILLS_DIR).as_posix()):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(recon_script),
                        "--slice-refs",
                        "--refs-dir",
                        str(rdir),
                        "--query",
                        "security,cache,boundary,migration",
                        "--max-bytes",
                        "6144",
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertLessEqual(len(proc.stdout.encode("utf-8")), 6144)

    def test_pde_check_skill_passes_all_17_skills(self):
        checker = SKILLS_DIR / ROUTER_SKILL / "scripts/pde_check_skill.py"
        for skill_name in ALL_SKILLS:
            with self.subTest(skill=skill_name):
                proc = subprocess.run(
                    [sys.executable, "-B", str(checker), "--path", str(SKILLS_DIR / skill_name)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"{skill_name}: {proc.stdout}\n{proc.stderr}")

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

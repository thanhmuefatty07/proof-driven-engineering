import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
SKILL = SKILLS / "proof-driven-engineering"
SPECIALISTS = (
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
ALL_SKILLS = ("proof-driven-engineering", *SPECIALISTS)
V1_V2_ALL_SKILLS = ("proof-driven-engineering", *(s for s in SPECIALISTS if s != "pde-check-skill"))


def _has_git_rev(rev: str) -> bool:
    proc = subprocess.run(
        ["git", "cat-file", "-e", f"{rev}^{{commit}}"],
        cwd=ROOT,
        capture_output=True,
    )
    return proc.returncode == 0


def _git_checkout_skill(rev: str, target: Path) -> None:
    out = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", rev, "skills/proof-driven-engineering"],
        cwd=ROOT,
    ).decode("utf-8")
    target.mkdir(parents=True, exist_ok=True)
    for line in out.splitlines():
        rel = line.removeprefix("skills/proof-driven-engineering/")
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(subprocess.check_output(["git", "show", f"{rev}:{line}"], cwd=ROOT))


def _install_git_release(rev: str, skills_root: Path, suite: bool) -> None:
    """Archive skills + scripts/build_skills.py from historical rev and run THAT rev's builder."""
    raw_tar = subprocess.check_output(
        ["git", "archive", "--format=tar", rev, "skills", "scripts/build_skills.py"],
        cwd=ROOT,
    )
    with tempfile.TemporaryDirectory() as extract_tmp:
        extract_root = Path(extract_tmp)
        with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:") as archive:
            for member in archive.getmembers():
                if not member.isfile():
                    continue
                rel = Path(member.name)
                if rel.is_absolute() or ".." in rel.parts:
                    raise ValueError(f"Unexpected archive path: {member.name}")
                dest = extract_root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                extracted = archive.extractfile(member)
                assert extracted is not None
                dest.write_bytes(extracted.read())
        out_dir = extract_root / "built"
        cmd = [sys.executable, "-B", str(extract_root / "scripts/build_skills.py"), str(out_dir)]
        if suite:
            cmd.append("--suite")
        proc = subprocess.run(cmd, cwd=extract_root, capture_output=True, text=True, timeout=20, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"Historical build_skills.py at {rev} failed: {proc.stderr}")
        skills_root.mkdir(parents=True, exist_ok=True)
        for item in sorted(out_dir.iterdir()):
            item.rename(skills_root / item.name)


class PackageTests(unittest.TestCase):
    def test_manifest_can_be_loaded_by_a_skill_consumer(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        _, frontmatter, body = text.split("---", 2)
        metadata = yaml.safe_load(frontmatter)
        self.assertEqual(metadata["name"], SKILL.name)
        self.assertEqual(metadata["metadata"]["version"], "3.0.0")
        self.assertIsInstance(metadata["description"], str)
        self.assertTrue(0 < len(metadata["description"]) <= 130)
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

    def test_standalone_zip_and_split_suite_builds_execute_without_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            builder = [sys.executable, "-B", str(ROOT / "scripts/build_skills.py")]

            def run(*args):
                return subprocess.run(args, cwd=dest, capture_output=True, timeout=20)

            # 1. Plugin validation CLI
            chk = run(*builder, "--check-plugins")
            self.assertEqual(chk.returncode, 0, chk.stderr)

            # 2. Standalone router zip (auto-bundles all 15 specialists)
            self.assertEqual(run(*builder, "one", "--zip").returncode, 0)
            self.assertEqual(run(*builder, "one", "--zip").returncode, 1)  # refuses overwrite
            zip_path = dest / "one" / f"{SKILL.name}.zip"
            with zipfile.ZipFile(zip_path) as archive:
                names = set(archive.namelist())
                self.assertIn("proof-driven-engineering/SKILL.md", names)
                self.assertIn("proof-driven-engineering/agents/openai.yaml", names)
                self.assertIn("proof-driven-engineering/scripts/task_contract.py", names)
                self.assertIn("proof-driven-engineering/scripts/check_evidence.py", names)
                self.assertIn("proof-driven-engineering/scripts/compare_bench.py", names)
                self.assertIn("proof-driven-engineering/scripts/pde_recon.py", names)
                self.assertIn("proof-driven-engineering/scripts/pde_audit.py", names)
                self.assertIn("proof-driven-engineering/scripts/pde_check_skill.py", names)
                for spec in SPECIALISTS:
                    self.assertIn(f"proof-driven-engineering/references/specialists/{spec}.md", names)
                # Extract standalone archive alone (no sibling skills) and run task_contract.py
                standalone_dir = dest / "standalone_unpacked"
                archive.extractall(standalone_dir)

            unpacked_router = standalone_dir / "proof-driven-engineering"
            brief_v2 = {
                "schema_version": 2,
                "goal": "Verify standalone zip routing",
                "complexity_tier": "standard",
                "authority_ceiling": "local-verify",
                "constraints": [],
                "requirements": [
                    dict(
                        id="R1",
                        intent="security",
                        effect="local-verify",
                        source="user",
                        target="auth.py",
                        need="Check authz denial",
                        accept="Denied",
                        checks=["auth-deny"],
                        boundaries=["data"],
                    )
                ],
            }
            (dest / "brief_v2.json").write_text(json.dumps(brief_v2), encoding="utf-8")
            proc = run(
                sys.executable,
                "-B",
                unpacked_router / "scripts/task_contract.py",
                "brief_v2.json",
                "--format",
                "json",
                "--lint",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            compiled = json.loads(proc.stdout.decode("utf-8"))
            procs = compiled["requirements"][0]["procedures"]
            self.assertEqual(
                procs,
                [
                    "references/specialists/pde-security.md",
                    "references/specialists/pde-migrate.md",
                ],
            )
            for rel in procs:
                self.assertTrue((unpacked_router / rel).is_file())

            # 3. --split / --suite builds all 16 clean skills with zero 15-file bloat
            self.assertEqual(run(*builder, "split", "--split").returncode, 0)
            self.assertEqual({p.name for p in (dest / "split").iterdir()}, set(ALL_SKILLS))

            # Router in --split has NO duplicated references/specialists/ bloat
            self.assertFalse((dest / "split/proof-driven-engineering/references/specialists").exists())

            # Surgical script bundling checks
            for spec in SPECIALISTS:
                folder = dest / "split" / spec
                scripts_dir = folder / "scripts"
                actual_scripts = (
                    sorted(p.name for p in scripts_dir.iterdir()) if scripts_dir.is_dir() else []
                )
                if spec in ("pde-optimize", "pde-systems"):
                    self.assertEqual(actual_scripts, ["compare_bench.py"])
                elif spec == "pde-verify":
                    self.assertEqual(actual_scripts, ["check_evidence.py", "task_contract.py"])
                elif spec in ("pde-review", "pde-security"):
                    self.assertEqual(actual_scripts, ["pde_audit.py", "pde_recon.py"])
                elif spec == "pde-check-skill":
                    self.assertEqual(actual_scripts, ["pde_check_skill.py"])
                else:
                    self.assertEqual(actual_scripts, [])

            # pde-verify's task_contract.py resolves sibling ../pde-*/SKILL.md in suite layout
            proc_verify = run(
                sys.executable,
                "-B",
                dest / "split/pde-verify/scripts/task_contract.py",
                "brief_v2.json",
                "--format",
                "xml",
            )
            self.assertEqual(proc_verify.returncode, 0, proc_verify.stderr)
            xml_procs = [p.text for p in ET.fromstring(proc_verify.stdout).iter("procedure")]
            self.assertEqual(xml_procs, ["../pde-security/SKILL.md", "../pde-migrate/SKILL.md"])

            # --suite --zip creates 16 zip files
            self.assertEqual(run(*builder, "suite_zips", "--suite", "--zip").returncode, 0)
            self.assertEqual(
                {p.name for p in (dest / "suite_zips").iterdir()},
                {f"{name}.zip" for name in ALL_SKILLS},
            )

    def test_installer_router_and_suite_upgrades_and_refuses_customizations(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = home / ".gemini/config/skills" / SKILL.name
            installer = [sys.executable, "-B", str(ROOT / "scripts/update_local.py")]

            def run(*options):
                env = dict(os.environ, USERPROFILE=tmp, HOME=tmp)
                return subprocess.run(
                    [*installer, *options], env=env, cwd=tmp, capture_output=True, timeout=20
                )

            # Dry run makes no writes
            self.assertEqual(run("antigravity").returncode, 0)
            self.assertFalse(target.exists())

            # Fresh router install
            res = run("antigravity", "--apply")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual((target / "SKILL.md").read_bytes(), (SKILL / "SKILL.md").read_bytes())
            self.assertTrue((target / "references/specialists/pde-verify.md").is_file())
            self.assertFalse((home / ".agents").exists())
            # Idempotent re-run
            self.assertEqual(run("antigravity", "--apply").returncode, 0)

            # Divergent customized router refused without overwriting
            (target / "agents/openai.yaml").write_bytes(b"local customization")
            self.assertEqual(run("antigravity", "--apply").returncode, 1)
            self.assertEqual((target / "agents/openai.yaml").read_bytes(), b"local customization")

        # Upgrade from clean v0.6.0 (8f7fcc6) and v0.7.0 (75d6b2d) retains rollback backup
        for rev in ("8f7fcc6", "75d6b2d"):
            if not _has_git_rev(rev):
                continue
            with self.subTest(rev=rev), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                target = home / ".agents/skills" / SKILL.name
                _git_checkout_skill(rev, target)
                env = dict(os.environ, USERPROFILE=tmp, HOME=tmp)
                proc = subprocess.run(
                    [sys.executable, "-B", str(ROOT / "scripts/update_local.py"), "codex", "--suite", "--apply"],
                    env=env,
                    cwd=tmp,
                    capture_output=True,
                    timeout=20,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                installed = {p.name for p in (home / ".agents/skills").iterdir()}
                self.assertEqual(installed, set(ALL_SKILLS))
                # Rollback backup staged outside discovery (.agents/skills)
                backups = list((home / ".agents").glob(".pde-upgrade-*/previous/proof-driven-engineering"))
                self.assertEqual(len(backups), 1)
                self.assertEqual(list((home / ".agents/skills").glob(".pde-upgrade-*")), [])

                # Customizing one specialist blocks entire --suite update without partial writes
                custom_file = home / ".agents/skills/pde-verify/SKILL.md"
                custom_file.write_bytes(b"customized pde-verify")
                proc2 = subprocess.run(
                    [sys.executable, "-B", str(ROOT / "scripts/update_local.py"), "codex", "--suite", "--apply"],
                    env=env,
                    cwd=tmp,
                    capture_output=True,
                    timeout=20,
                )
                self.assertEqual(proc2.returncode, 1)
                self.assertEqual(custom_file.read_bytes(), b"customized pde-verify")

    def test_installer_seamless_upgrade_from_v1_0_0_and_v2_0_0_and_claude_host(self):
        scripts_dir = str(ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import build_skills
        import update_local

        installer = [sys.executable, "-B", str(ROOT / "scripts/update_local.py")]

        # 0. New 'claude' host (~/.claude/skills): dry-run, --apply, --suite --apply, customize refusal
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            env = dict(os.environ, USERPROFILE=str(home), HOME=str(home))
            claude_skills = home / ".claude/skills"
            self.assertEqual(
                subprocess.run([*installer, "claude"], env=env, cwd=tmp, capture_output=True, timeout=20).returncode,
                0,
            )
            self.assertFalse(claude_skills.exists())
            res_c = subprocess.run(
                [*installer, "claude", "--apply"], env=env, cwd=tmp, capture_output=True, timeout=20
            )
            self.assertEqual(res_c.returncode, 0, res_c.stderr)
            self.assertTrue((claude_skills / SKILL.name / "scripts/pde_audit.py").is_file())
            res_cs = subprocess.run(
                [*installer, "claude", "--suite", "--apply"], env=env, cwd=tmp, capture_output=True, timeout=20
            )
            self.assertEqual(res_cs.returncode, 0, res_cs.stderr)
            self.assertEqual({p.name for p in claude_skills.iterdir()}, set(ALL_SKILLS))
            tamper = claude_skills / "pde-check-skill/SKILL.md"
            tamper.write_bytes(tamper.read_bytes() + b"\n")
            self.assertEqual(
                subprocess.run(
                    [*installer, "claude", "--suite", "--apply"], env=env, cwd=tmp, capture_output=True, timeout=20
                ).returncode,
                1,
            )

        for rev, label in (("f953e49", "v1.0.0"), ("8ed8cf7a", "v2.0.0")):
            if not _has_git_rev(rev):
                continue

            # 1. Clean router -> v3.0.0 standalone router & v3.0.0 17-skill --suite
            for upgrade_suite in (False, True):
                with self.subTest(from_rev=label, from_kind="router", to_suite=upgrade_suite), tempfile.TemporaryDirectory() as tmp:
                    home = Path(tmp).resolve()
                    skills_root = home / ".agents/skills"
                    _install_git_release(rev, skills_root, suite=False)
                    env = dict(os.environ, USERPROFILE=str(home), HOME=str(home))
                    cmd = [*installer, "codex", "--apply"]
                    if upgrade_suite:
                        cmd.insert(-1, "--suite")
                    proc = subprocess.run(cmd, env=env, cwd=tmp, capture_output=True, timeout=20)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    self.assertEqual(
                        (skills_root / SKILL.name / "SKILL.md").read_bytes(),
                        (SKILL / "SKILL.md").read_bytes(),
                    )
                    backups = list((home / ".agents").glob(".pde-upgrade-*/previous/proof-driven-engineering"))
                    self.assertEqual(len(backups), 1)
                    self.assertEqual(list((home / ".agents/skills").glob(".pde-upgrade-*")), [])
                    if upgrade_suite:
                        self.assertEqual({p.name for p in skills_root.iterdir()}, set(ALL_SKILLS))
                    else:
                        self.assertTrue(
                            (skills_root / SKILL.name / "references/specialists/pde-check-skill.md").is_file()
                        )

            # 2. Clean 16-skill --suite -> v3.0.0 17-skill --suite (backs up 16, creates pde-check-skill)
            with self.subTest(from_rev=label, from_kind="suite", to_suite=True), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp).resolve()
                skills_root = home / ".agents/skills"
                _install_git_release(rev, skills_root, suite=True)
                env = dict(os.environ, USERPROFILE=str(home), HOME=str(home))
                proc = subprocess.run(
                    [*installer, "codex", "--suite", "--apply"],
                    env=env,
                    cwd=tmp,
                    capture_output=True,
                    timeout=20,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual({p.name for p in skills_root.iterdir()}, set(ALL_SKILLS))
                expected_suite = build_skills.suite_resources()
                for name, payload in expected_suite.items():
                    self.assertEqual(
                        update_local.inventory(skills_root / name),
                        update_local.digest(payload),
                        f"{name} digest mismatch after {label} -> v3.0.0 --suite upgrade",
                    )
                backup_dirs = list((home / ".agents").glob(".pde-upgrade-*/previous"))
                self.assertEqual(len(backup_dirs), 1)
                self.assertEqual({p.name for p in backup_dirs[0].iterdir()}, set(V1_V2_ALL_SKILLS))
                self.assertEqual(list(skills_root.glob(".pde-upgrade-*")), [])

            # 3. Clean 16-skill --suite with 1-byte specialist customization refused atomically
            with self.subTest(from_rev=label, from_kind="suite_tampered"), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp).resolve()
                skills_root = home / ".agents/skills"
                _install_git_release(rev, skills_root, suite=True)
                target_file = skills_root / "pde-security/SKILL.md"
                target_file.write_bytes(target_file.read_bytes() + b" ")
                before_digests = {name: update_local.inventory(skills_root / name) for name in V1_V2_ALL_SKILLS}
                env = dict(os.environ, USERPROFILE=str(home), HOME=str(home))
                proc = subprocess.run(
                    [*installer, "codex", "--suite", "--apply"],
                    env=env,
                    cwd=tmp,
                    capture_output=True,
                    timeout=20,
                )
                self.assertEqual(proc.returncode, 1)
                for name in V1_V2_ALL_SKILLS:
                    self.assertEqual(update_local.inventory(skills_root / name), before_digests[name])

            # 4. Clean 16-skill --suite -> v3.0.0 standalone router
            with self.subTest(from_rev=label, from_kind="suite_to_router"), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp).resolve()
                skills_root = home / ".agents/skills"
                _install_git_release(rev, skills_root, suite=True)
                env = dict(os.environ, USERPROFILE=str(home), HOME=str(home))
                proc = subprocess.run(
                    [*installer, "codex", "--apply"],
                    env=env,
                    cwd=tmp,
                    capture_output=True,
                    timeout=20,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(
                    update_local.inventory(skills_root / SKILL.name),
                    update_local.digest(build_skills.resources()),
                )

    def test_installer_clean_v2_router_and_suite_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = dict(os.environ, USERPROFILE=tmp, HOME=tmp)
            installer = [sys.executable, "-B", str(ROOT / "scripts/update_local.py")]

            def run(*options):
                return subprocess.run([*installer, *options], env=env, cwd=tmp, capture_output=True, timeout=20)

            # Standalone router -> --suite -> standalone router roundtrip
            self.assertEqual(run("antigravity", "--apply").returncode, 0)
            self.assertTrue((home / ".gemini/config/skills/proof-driven-engineering/references/specialists/pde-verify.md").is_file())
            res_suite = run("antigravity", "--suite", "--apply")
            self.assertEqual(res_suite.returncode, 0, res_suite.stderr)
            self.assertEqual({p.name for p in (home / ".gemini/config/skills").iterdir()}, set(ALL_SKILLS))
            self.assertFalse((home / ".gemini/config/skills/proof-driven-engineering/references/specialists").exists())
            res_back = run("antigravity", "--apply")
            self.assertEqual(res_back.returncode, 0, res_back.stderr)
            self.assertTrue((home / ".gemini/config/skills/proof-driven-engineering/references/specialists/pde-verify.md").is_file())
            # Any single-byte edit is still rejected
            skill_md = home / ".gemini/config/skills/proof-driven-engineering/SKILL.md"
            skill_md.write_bytes(skill_md.read_bytes() + b"\n")
            self.assertEqual(run("antigravity", "--suite", "--apply").returncode, 1)

    def test_installer_rolls_back_live_target_when_second_rename_fails(self):
        scripts_dir = str(ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import update_local
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            target = home / ".agents/skills" / SKILL.name
            if _has_git_rev("75d6b2d"):
                _git_checkout_skill("75d6b2d", target)
                target_suite = False
            else:
                update_local.update(home, "codex", apply=True, suite=False)
                target_suite = True
            orig_digest = update_local.inventory(target)
            real_rename = Path.rename

            def fail_on_staged_to_target(self_path, dst):
                if dst == target.resolve() and self_path.parent.name != "previous":
                    raise OSError("simulated mid-swap rename failure")
                return real_rename(self_path, dst)

            with mock.patch.object(Path, "rename", fail_on_staged_to_target):
                with self.assertRaises(OSError):
                    update_local.update(home, "codex", apply=True, suite=target_suite)

            self.assertTrue(target.is_dir(), "Live target must be restored on mid-swap rename failure")
            self.assertEqual(update_local.inventory(target), orig_digest)

        # Multi-skill rollback during v1.0.0 -> v3.0.0 17-skill --suite upgrade
        if _has_git_rev("f953e49"):
            with tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp).resolve()
                skills_root = home / ".agents/skills"
                _install_git_release("f953e49", skills_root, suite=True)
                orig_digests = {name: update_local.inventory(skills_root / name) for name in V1_V2_ALL_SKILLS}
                fail_target = (skills_root / "pde-plan").resolve()
                real_rename = Path.rename

                def fail_mid_suite(self_path, dst):
                    if dst == fail_target and self_path.parent.name != "previous":
                        raise OSError("simulated mid-suite rename failure")
                    return real_rename(self_path, dst)

                with mock.patch.object(Path, "rename", fail_mid_suite):
                    with self.assertRaises(OSError):
                        update_local.update(home, "codex", apply=True, suite=True)

                for name in V1_V2_ALL_SKILLS:
                    skill_path = skills_root / name
                    self.assertTrue(skill_path.is_dir(), f"{name} missing after mid-suite rollback")
                    self.assertEqual(update_local.inventory(skill_path), orig_digests[name])

    def test_installer_refuses_symlinked_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            outside = home / "outside"
            outside.mkdir()
            agents_dir = home / ".agents"
            agents_dir.mkdir()
            link = agents_dir / "skills"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest("Symlinks unavailable in this environment")
            env = dict(os.environ, USERPROFILE=tmp, HOME=tmp)
            proc = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/update_local.py"), "codex", "--apply"],
                env=env,
                cwd=tmp,
                capture_output=True,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(list(outside.iterdir()), [])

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

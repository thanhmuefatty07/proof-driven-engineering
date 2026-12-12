import argparse
import re
import sys
import zipfile
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1] / "skills/proof-driven-engineering"
TRIGGERS = {
    "research": "Verify technical claims, compare engineering alternatives, or check upstream evidence against a specific version.",
    "diagnose": "Isolate a failed build, incident or regression before making changes. Trace the first broken invariant.",
    "design": "Choose an architecture, evaluate feasibility or plan system boundaries under competing constraints.",
    "implement": "Build a feature, repair a diagnosed defect or refactor an existing code path while preserving callers.",
    "migrate": "Plan or implement a data migration, schema rollout or backwards-compatible change to a public contract.",
    "optimize": "Investigate a performance bottleneck or validate a proposed improvement under a representative workload.",
    "test": "Design, execute or assess tests, reproduce a regression or check whether coverage can detect a specific fault.",
    "review": "Review a diff, pull request, implementation or engineering claim for actionable defects and verification gaps.",
    "operate": "Inspect or tune a running service, device, network or power setting with rollback and effective state checks.",
    "release": "Publish a revision, install a package or synchronize multiple destinations and verify each receipt.",
}


def resources():
    main = (SOURCE / "SKILL.md").read_text(encoding="utf-8")
    paths = {"SKILL.md", "agents/openai.yaml"}
    paths.update(re.findall(r"\]\(((?:references|scripts)/[\w-]+\.(?:md|py))\)", main))
    files = {}
    for relative in sorted(paths):
        source = SOURCE / relative
        if source.resolve(strict=True) != source or not source.is_file():
            raise ValueError(f"Expected a regular distribution file: {relative}")
        files[relative] = source.read_bytes()
    return files


def specialist(files, intent):
    name = f"pde-{intent}"
    main = files["SKILL.md"].decode()
    route = re.search(rf"^\| {intent} \|.*?\]\((references/[\w-]+\.md)\)", main, re.M)
    if not route or route[1] not in files:
        raise ValueError(f"Missing workflow: {intent}")
    main = re.sub(r"^name: .+$", f"name: {name}", main, count=1, flags=re.M)
    main = re.sub(r"^description: .+$", f"description: {TRIGGERS[intent]}", main, count=1, flags=re.M)
    cue = (f"Start with [{intent}]({route[1]}) after interpreting the request. "
           "Keep other outcomes separately scoped. Use bundled procedures without invoking sibling packages.")
    main = main.replace("# Proof-Driven Engineering\n", f"# Proof-Driven Engineering / {intent}\n\n{cue}\n", 1)
    metadata = f'''interface:
  display_name: "PDE / {intent.capitalize()}"
  short_description: "Apply the {intent} workflow and verify the outcome"
  default_prompt: "Use ${name} to scope this request and verify the result."
policy:
  allow_implicit_invocation: true
'''
    return name, {**files, "SKILL.md": main.encode(), "agents/openai.yaml": metadata.encode()}


def export(destination, name, files, archive):
    if archive:
        with zipfile.ZipFile(destination / f"{name}.zip", "x") as bundle:
            for path, data in files.items():
                entry = zipfile.ZipInfo(f"{name}/{path}")
                entry.external_attr = 0o100644 << 16
                bundle.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
    else:
        folder = destination / name
        folder.mkdir()
        for path, data in files.items():
            target = folder / path
            target.parent.mkdir(exist_ok=True)
            with target.open("xb") as stream:
                stream.write(data)
    print(f"{name}: {len(files)} files")


def main():
    parser = argparse.ArgumentParser(description="Build clean portable packages in a new directory")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--split", action="store_true", help="Build independent named workflow skills")
    parser.add_argument("--zip", action="store_true", help="Write one archive per skill")
    args = parser.parse_args()
    try:
        if args.destination.resolve().is_relative_to(SOURCE):
            raise ValueError("Choose a destination outside the source skill")
        files = resources()
        outputs = ([specialist(files, key) for key in TRIGGERS] if args.split
                   else [(SOURCE.name, files)])
        args.destination.mkdir(parents=True)
        for name, payload in outputs:
            export(args.destination, name, payload, args.zip)
    except (OSError, ValueError) as exc:
        print(f"Package build failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

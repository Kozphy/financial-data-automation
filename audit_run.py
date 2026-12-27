"""Create or verify an isolated financial reporting run. See AUDIT_RUN.md."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def create(source, folder, mapping=None, language="en"):
    from run_pipeline import run_pipeline

    folder.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as tmp:
        def snapshot(path, role):
            copy = Path(tmp) / (role + path.suffix)
            copy.write_bytes(path.read_bytes())
            return copy

        data = snapshot(source, "input")
        rules = snapshot(mapping, "mapping") if mapping else None
        audit = folder / "audit.jsonl"
        result = run_pipeline(data, output_dir=folder, evidence_path=audit,
                              mapping_path=rules, language=language)
        if result["clean_rows"] + result["rejected_rows"] != result["input_rows"]:
            raise ValueError("Row counts do not reconcile")
        manifest = {
            "schema": 1,
            "run_id": result["run_id"],
            "input": digest(data),
            "mapping": digest(rules) if rules else None,
            "files": {p.name: digest(p) for p in [audit, *map(Path, result["outputs"])]},
        }
    target = folder / "manifest.json"
    target.write_text(json.dumps(manifest, sort_keys=True, indent=2), encoding="utf-8")
    return digest(target)


def verify(source, folder, expected, mapping=None):
    raw = (folder / "manifest.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Manifest digest mismatch")
    manifest = json.loads(raw)
    if manifest["schema"] != 1:
        raise ValueError("Unsupported manifest")
    if digest(source) != manifest["input"]:
        raise ValueError("Input mismatch")
    if (digest(mapping) if mapping else None) != manifest["mapping"]:
        raise ValueError("Mapping mismatch")
    for name, checksum in manifest["files"].items():
        if Path(name).name != name or digest(folder / name) != checksum:
            raise ValueError(f"Artifact mismatch: {name}")
    return manifest["run_id"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="action")
    for name in ("create", "verify"):
        cmd = commands.add_parser(name)
        cmd.add_argument("source", type=Path)
        cmd.add_argument("folder", type=Path)
        cmd.add_argument("--mapping", type=Path)
        if name == "create":
            cmd.add_argument("--language", choices=["en", "zh-TW"], default="en")
        else:
            cmd.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        if args.action == "create":
            print(create(args.source, args.folder, args.mapping, args.language))
        else:
            print("Verified", verify(args.source, args.folder, args.sha256, args.mapping))
    except Exception as error:
        print(f"Audit {args.action} failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

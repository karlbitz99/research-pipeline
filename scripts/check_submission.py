"""Run local checks, reproduce both fixture topics, and optionally publish safe examples.

This script never selects live mode. Published examples contain only the application's
synthetic teaching sources, their instructions, and the resulting text/JSON artifacts.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from research_pipeline.engine import implementation_hash, replay

ROOT = Path(__file__).resolve().parents[1]


def run_command(arguments: list[str], results: list[dict]) -> str:
    result = subprocess.run(
        [sys.executable, *arguments], cwd=ROOT, text=True, capture_output=True, timeout=180
    )
    output = result.stdout + result.stderr
    results.append({"command": "python " + " ".join(arguments), "exit_code": result.returncode})
    if result.returncode:
        raise RuntimeError(output)
    print(output.rstrip())
    return result.stdout


def ensure_installed_code_matches() -> None:
    # Load the source file hash with the same normalization used by the runtime.
    sources = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
               for p in sorted((ROOT / "src/research_pipeline").glob("*.py"))}
    serialized = json.dumps(sources, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    if hashlib.sha256(serialized.encode()).hexdigest() != implementation_hash():
        raise RuntimeError(
            "Installed code differs from src/. Rebuild with uv sync --locked --no-editable "
            "--reinstall-package icm-research-pipeline before running the check."
        )


def publish_example(run: Path, topic: str) -> None:
    manifest = json.loads((run / "manifest.json").read_text())
    if manifest["mode"] != "demo" or manifest["fixture"] != topic:
        raise RuntimeError("Only explicitly identified synthetic demo runs can be published.")
    if manifest["usage"]["external_requests"] or manifest["status"] != "complete":
        raise RuntimeError("Published examples must be complete and have zero external calls.")
    if any((run / "inputs").glob("*")):
        raise RuntimeError("Local input files cannot be included in published examples.")
    allowed = {
        "brief.json", "manifest.json", "report.md", "sources.md", "usage.json", "traceability.json",
        "01_scope", "02_discover", "03_read", "04_evidence", "05_draft", "06_verify",
        "factory", "recordings", "reviews", "environment",
    }
    destination = ROOT / "examples" / topic
    destination.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="example-", dir=destination.parent) as temporary:
        stage = Path(temporary) / topic
        stage.mkdir()
        for child in run.iterdir():
            if child.name not in allowed:
                continue
            if child.is_dir():
                shutil.copytree(child, stage / child.name)
            else:
                shutil.copy2(child, stage / child.name)
        # This is a generated inspection view, not an authoritative handoff.
        library = stage / "sources.md"
        if library.exists():
            library.write_text("\n".join(line.rstrip() for line in library.read_text().splitlines()) + "\n")
        if destination.exists():
            shutil.rmtree(destination)
        shutil.move(str(stage), destination)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--architecture-run", help="Use a completed, reviewed architecture fixture run")
    parser.add_argument("--publish-examples", action="store_true")
    args = parser.parse_args()
    commands = []
    try:
        ensure_installed_code_matches()
        run_command(["-m", "pytest"], commands)
        run_command(["-m", "ruff", "check", "."], commands)
        examples = []
        for topic in ("architecture", "urban-trees"):
            if topic == "architecture" and args.architecture_run:
                if Path(args.architecture_run).name != args.architecture_run:
                    raise RuntimeError("Use a run ID, not a path.")
                run = ROOT / "runs" / args.architecture_run
            else:
                output = run_command(
                    ["-m", "research_pipeline.cli", "demo", "--topic", topic, "--auto-approve"],
                    commands,
                )
                run_id = next(line.removeprefix("Run: ") for line in output.splitlines()
                              if line.startswith("Run: "))
                run = ROOT / "runs" / run_id
            manifest = json.loads((run / "manifest.json").read_text())
            runtime = replay(ROOT, run)
            report = (run / "report.md").read_bytes()
            if report != (runtime.run / "report.md").read_bytes():
                raise RuntimeError("Saved report differs from its replay.")
            if runtime.manifest.usage.external_requests:
                raise RuntimeError("An offline replay made external requests.")
            if args.publish_examples:
                publish_example(run, topic)
            examples.append({
                "topic": topic, "run_id": manifest["run_id"],
                "replay_run_id": runtime.manifest.run_id,
                "status": manifest["status"], "report_sha256": hashlib.sha256(report).hexdigest(),
                "review_gates": len(manifest["reviews"]),
                "edited_gates": [r["stage"] for r in manifest["reviews"]
                                 if r["before_hashes"] != r["after_hashes"]],
                "identical_replay": True, "external_requests": runtime.manifest.usage.external_requests,
            })
        record = {
            "validated_at": datetime.now(timezone.utc).isoformat(),
            "implementation_sha256": implementation_hash(),
            "python": sys.version.split()[0], "commands": commands, "examples": examples,
            "live_validation": "not performed by this offline check",
        }
        (ROOT / ".checks").mkdir(exist_ok=True)
        (ROOT / ".checks/submission.json").write_text(json.dumps(record, indent=2) + "\n")
        print("Submission check passed. Results: .checks/submission.json")
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"Submission check failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

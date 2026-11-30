"""Replay a published synthetic example without constructing a live client."""

import argparse
from pathlib import Path

from research_pipeline.engine import replay
from research_pipeline.storage import PipelineError, safe_error


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topic", choices=["architecture", "urban-trees"])
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    source = root / "examples" / args.topic
    try:
        if not (source / "manifest.json").is_file():
            raise PipelineError("Example not found; run the submission check to generate examples.")
        runtime = replay(root, source)
        original = (source / "report.md").read_bytes()
        replayed = (runtime.run / "report.md").read_bytes()
        if original != replayed or runtime.manifest.usage.external_requests:
            raise PipelineError("Replay did not match the saved report without external calls.")
        print(f"Replay complete: {runtime.manifest.run_id}")
        print("Report: byte-identical to the saved example")
        print("External requests: 0")
        print(f"Output: {runtime.run / 'report.md'}")
    except (PipelineError, OSError) as exc:
        print(f"Replay stopped: {safe_error(exc)}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

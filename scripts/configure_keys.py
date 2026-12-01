"""Save API credentials locally using hidden Terminal prompts.

Run in your own terminal with: uv run --no-editable python scripts/configure_keys.py
No API request is made. Existing non-credential settings and comments are preserved.
"""

import getpass
import os
import re
import sys
import tempfile
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("HF_TOKEN", "SERPAPI_API_KEY")
ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?(HF_TOKEN|SERPAPI_API_KEY)\s*=")
PROFILE = {"HF_MODEL_ID": "Qwen/Qwen3-32B:deepinfra", "HF_PROVIDER": "auto"}


def current_values(path: Path) -> dict[str, str]:
    values = {}
    if path.is_symlink():
        raise ValueError("Refusing to configure a symlink; .env must be a local regular file.")
    if path.exists():
        for line in path.read_text().splitlines():
            match = ASSIGNMENT.match(line)
            if match:
                values[match[1]] = line.split("=", 1)[1].strip().strip("\"'")
    return values


def save_credentials(path: Path, hf_token: str, serpapi_key: str) -> None:
    existing = current_values(path)
    values = {
        "HF_TOKEN": hf_token.strip() or existing.get("HF_TOKEN", ""),
        "SERPAPI_API_KEY": serpapi_key.strip() or existing.get("SERPAPI_API_KEY", ""),
    }
    if not re.fullmatch(r"hf_[A-Za-z0-9]+", values["HF_TOKEN"]):
        raise ValueError("HF_TOKEN must be the complete token beginning hf_, without spaces or quotes.")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", values["SERPAPI_API_KEY"]):
        raise ValueError("SERPAPI_API_KEY must be the complete key, without spaces or quotes.")
    placeholders = {"your_key", "your_token", "your_serpapi_key", "hf_yourtoken", "hf_your_token"}
    if any(value.lower() in placeholders for value in values.values()):
        raise ValueError("Replace example placeholders with the actual keys from your accounts.")
    lines = path.read_text().splitlines() if path.exists() else ["# Local credentials; ignored by Git."]
    output, seen = [], set()
    for line in lines:
        match = ASSIGNMENT.match(line)
        if match:
            key = match[1]
            if key not in seen:
                output.append(f"{key}={values[key]}")
                seen.add(key)
        else:
            output.append(line)
    output.extend(f"{key}={values[key]}" for key in KEYS if key not in seen)
    for key, value in PROFILE.items():
        pattern = re.compile(rf"^\s*(?:export\s+)?{key}\s*=")
        if not any(pattern.match(line) for line in output):
            output.append(f"{key}={value}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".env.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write("\n".join(output) + "\n")
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main() -> int:
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        print("Run this command in your own Terminal window so key input can be hidden.", file=sys.stderr)
        return 2
    path = ROOT / ".env"
    try:
        existing = current_values(path)
        entered = []
        for key in KEYS:
            suffix = " (Enter keeps the saved value)" if existing.get(key) else ""
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                entered.append(getpass.getpass(f"{key}{suffix}: "))
        save_credentials(path, *entered)
    except getpass.GetPassWarning:
        print("Input could not be hidden; setup stopped without saving keys.", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        # Error messages describe the field or filesystem, never the submitted value.
        print(f"Keys were not saved: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nSetup cancelled; existing credentials were preserved.", file=sys.stderr)
        return 1
    print("Keys saved locally to .env with owner-only permissions. Values were not printed.")
    print("Next: uv run --env-file .env --no-editable research doctor")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

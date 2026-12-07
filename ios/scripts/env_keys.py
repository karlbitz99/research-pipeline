"""Copy the API keys from a .env file into a file for the iPhone app to import. See docs/ios.md.

    env_keys.py ENV_FILE OUT_FILE

build_app.sh runs this. It reads only HF_TOKEN and SERPAPI_API_KEY, writes them as JSON to
OUT_FILE (which build_app.sh creates with owner-only permissions), and prints the names it wrote.
Values never reach the terminal, a command line or a log.
"""

import json
import os
import re
import sys
from pathlib import Path

KEYS = ("HF_TOKEN", "SERPAPI_API_KEY")
LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
KEY_TEXT = re.compile(r"[\x21-\x7e]{8,512}")  # What the app accepts; see keyimport.py.


def read_keys(path: Path) -> tuple[dict[str, str], list[str]]:
    """Return the usable keys in a .env file, and the names of any that are set but unusable.

    Later lines win, as they do for uv and the shell. A blank value counts as not set, so it
    never removes a key already saved on the phone.
    """
    found: dict[str, str | None] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = LINE.match(line)
        if not match or match[1] not in KEYS:
            continue
        value = match[2]
        if value[:1] in {'"', "'"}:
            end = value.find(value[0], 1)
            value = value[1:end] if end > 0 else None  # An unclosed quote is unusable.
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0]  # Drop an inline comment.
        found[match[1]] = value
    keys = {name: value for name, value in found.items() if value and KEY_TEXT.fullmatch(value)}
    unusable = [name for name, value in found.items() if value != "" and name not in keys]
    return keys, unusable


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    keys, unusable = read_keys(Path(argv[1]))
    for name in unusable:
        print(f"{name} in {argv[1]} is not one line of visible characters, so it was left out.",
              file=sys.stderr)
    # O_TRUNC keeps the file's owner-only mode; O_CREAT only applies if it vanished meanwhile.
    descriptor = os.open(argv[2], os.O_WRONLY | os.O_TRUNC | os.O_CREAT, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(keys, stream)
    print(" ".join(keys))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

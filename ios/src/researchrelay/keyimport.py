"""Keys handed over from the Mac's .env by build_app.sh. See docs/ios.md.

build_app.sh copies Library/keys-import.json into the app's data container, never its bundle,
over USB. The app saves the keys in the Keychain and deletes the file straight away, whatever
happens next. Nothing here prints, logs or keeps a value.

This module has no iOS imports, so the desktop tests can run it.
"""

import json
import re
from pathlib import Path

KEYS = ("HF_TOKEN", "SERPAPI_API_KEY")
KEY_TEXT = re.compile(r"[\x21-\x7e]{8,512}")  # The rule dashboard/server.py applies to typed keys.
LIMIT = 4096  # Two keys of at most 512 characters fit many times over.


class KeyImportError(Exception):
    """A key file that was read and deleted but not saved. The message never holds a value."""


def import_keys(path: Path, save) -> list[str]:
    """Save the keys in `path` with `save(changes)`, delete the file, and return the names.

    A non-empty value replaces the saved key, and an empty one removes it. A file that is not a
    JSON object of those names and valid values saves nothing. No file means nothing to do.
    """
    try:
        with path.open("rb") as stream:
            raw = stream.read(LIMIT + 1)
    except FileNotFoundError:
        return []
    except OSError:
        remove(path)
        raise KeyImportError("The keys from the Mac could not be read.") from None
    remove(path)  # Before anything else can fail, so the file never outlives this call.
    changes = parse(raw)
    try:
        save(changes)
    except Exception as exc:
        # A KeychainError names only the action and status; anything else, only its type.
        reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        raise KeyImportError(f"The keys from the Mac could not be saved: {reason}") from None
    return list(changes)


def parse(raw: bytes) -> dict[str, str | None]:
    if len(raw) > LIMIT:
        raise KeyImportError("The key file from the Mac is too large.")
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:  # Also covers UnicodeDecodeError.
        raise KeyImportError("The key file from the Mac is not valid JSON.") from None
    if (not isinstance(data, dict) or not data or not set(data) <= set(KEYS)
            or not all(isinstance(value, str) for value in data.values())):
        raise KeyImportError("The key file from the Mac does not hold the expected keys.")
    changes: dict[str, str | None] = {}
    for name, value in data.items():
        value = value.strip()
        if value and not KEY_TEXT.fullmatch(value):
            raise KeyImportError(f"{name} from the Mac is not one line of visible characters.")
        changes[name] = value or None
    return changes


def remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass

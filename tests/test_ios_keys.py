"""Keys carried from the Mac's .env into the iPhone app: ios/scripts/env_keys.py writes the file
that build_app.sh copies over, and ios/src/researchrelay/keyimport.py takes it in."""

import importlib.util
import json
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


env_keys = load("env_keys", "ios/scripts/env_keys.py")
keyimport = load("keyimport", "ios/src/researchrelay/keyimport.py")

HF, SERP = "hf_TESTONLYabc123", "TESTONLYsearch123"


class Keychain:
    """Stands in for Device.save_keys."""

    def __init__(self, error=None):
        self.saved, self.error = [], error

    def save(self, changes):
        if self.error:
            raise self.error
        self.saved.append(changes)


def key_file(tmp_path, content):
    path = tmp_path / "keys-import.json"
    path.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode())
    return path


def test_import_saves_both_keys_and_deletes_the_file(tmp_path):
    path, keychain = key_file(tmp_path, {"HF_TOKEN": HF, "SERPAPI_API_KEY": f"  {SERP}\n"}), Keychain()
    assert keyimport.import_keys(path, keychain.save) == ["HF_TOKEN", "SERPAPI_API_KEY"]
    assert keychain.saved == [{"HF_TOKEN": HF, "SERPAPI_API_KEY": SERP}]
    assert not path.exists()


def test_import_of_an_empty_value_removes_that_key_only(tmp_path):
    path, keychain = key_file(tmp_path, {"SERPAPI_API_KEY": ""}), Keychain()
    assert keyimport.import_keys(path, keychain.save) == ["SERPAPI_API_KEY"]
    assert keychain.saved == [{"SERPAPI_API_KEY": None}]
    assert not path.exists()


def test_import_without_a_file_does_nothing(tmp_path):
    keychain = Keychain()
    assert keyimport.import_keys(tmp_path / "keys-import.json", keychain.save) == []
    assert keychain.saved == []


@pytest.mark.parametrize("content", [
    b"{not json", b"\xff\xfe", b"[]", b"{}", b'"hf_TESTONLYabc123"',
    {"HF_TOKEN": 12345678}, {"HF_TOKEN": HF, "OTHER": "TESTONLYvalue1"},
    {"HF_TOKEN": "hf TESTONLY with spaces"}, {"HF_TOKEN": "short"},
    {"HF_TOKEN": "x" * 600}, b"{" + b" " * 5000 + b"}",
])
def test_a_malformed_file_saves_nothing_is_deleted_and_never_echoed(tmp_path, content):
    path, keychain = key_file(tmp_path, content), Keychain()
    with pytest.raises(keyimport.KeyImportError) as raised:
        keyimport.import_keys(path, keychain.save)
    assert keychain.saved == [] and not path.exists()
    assert HF not in str(raised.value) and "TESTONLY" not in str(raised.value)
    # No chained exception carries the file's text into a traceback.
    error = raised.value
    assert error.__cause__ is None and (error.__context__ is None or error.__suppress_context__)


def test_a_keychain_refusal_still_deletes_the_file_and_names_no_value(tmp_path):
    class KeychainError(RuntimeError):
        pass

    path = key_file(tmp_path, {"HF_TOKEN": HF})
    keychain = Keychain(KeychainError("The Keychain refused to save a key (status -34018)."))
    with pytest.raises(keyimport.KeyImportError, match="status -34018") as raised:
        keyimport.import_keys(path, keychain.save)
    assert not path.exists() and HF not in str(raised.value)
    other = key_file(tmp_path, {"HF_TOKEN": HF})
    with pytest.raises(keyimport.KeyImportError, match="ValueError$"):
        keyimport.import_keys(other, Keychain(ValueError(f"bad {HF}")).save)
    assert not other.exists()


def test_an_unreadable_file_is_still_removed(tmp_path):
    path, keychain = key_file(tmp_path, {"HF_TOKEN": HF}), Keychain()
    path.chmod(0)
    with pytest.raises(keyimport.KeyImportError, match="could not be read"):
        keyimport.import_keys(path, keychain.save)
    assert keychain.saved == [] and not path.exists()


def test_env_reader_takes_only_the_two_keys_with_shell_style_quoting(tmp_path):
    env = tmp_path / ".env"
    env.write_text("\n".join([
        "# HF_TOKEN=hf_TESTONLYcommented",
        "HF_TOKEN=hf_TESTONLYold",
        f"export HF_TOKEN = '{HF}'",
        f'SERPAPI_API_KEY="{SERP}"  # the search key',
        "HF_MODEL_ID=Qwen/Qwen3-32B",
        "HF_PROVIDER=auto",
    ]) + "\n")
    assert env_keys.read_keys(env) == ({"HF_TOKEN": HF, "SERPAPI_API_KEY": SERP}, [])


def test_env_reader_skips_blank_keys_and_reports_unusable_ones_by_name(tmp_path):
    env = tmp_path / ".env"
    env.write_text(f"HF_TOKEN=\nSERPAPI_API_KEY='{SERP}\n")  # Blank, and an unclosed quote.
    assert env_keys.read_keys(env) == ({}, ["SERPAPI_API_KEY"])
    env.write_text("HF_TOKEN=hf TESTONLY spaced\nSERPAPI_API_KEY=short\n")
    assert env_keys.read_keys(env) == ({}, ["HF_TOKEN", "SERPAPI_API_KEY"])


def test_env_script_writes_a_private_file_and_prints_only_names(tmp_path):
    env, out = tmp_path / ".env", tmp_path / "keys-import.json"
    env.write_text(f"HF_TOKEN={HF}\nSERPAPI_API_KEY=bad value\nHF_PROVIDER=auto\n")
    out.touch(mode=0o600)
    result = subprocess.run([sys.executable, str(ROOT / "ios/scripts/env_keys.py"), str(env), str(out)],
                            capture_output=True, text=True, check=True)
    assert result.stdout == "HF_TOKEN\n"
    assert "SERPAPI_API_KEY" in result.stderr and "bad value" not in result.stderr
    assert HF not in result.stdout + result.stderr
    assert json.loads(out.read_text()) == {"HF_TOKEN": HF}
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    # What the script writes, the app takes in unchanged.
    keychain = Keychain()
    assert keyimport.import_keys(out, keychain.save) == ["HF_TOKEN"]
    assert keychain.saved == [{"HF_TOKEN": HF}]


def test_build_script_keeps_key_values_out_of_its_output_and_build_settings():
    script = (ROOT / "ios/scripts/build_app.sh").read_text()
    assert "set -x" not in script and "xtrace" not in script
    assert "--no-keys" in script and "--env-file" in script
    # The key file goes to the data container, never the bundle, and is removed with the scratch
    # folder however the script ends.
    assert "--domain-type appDataContainer" in script and "Library/keys-import.json" in script
    assert "trap 'rm -rf -- $scratch' EXIT" in script
    for line in script.splitlines():
        assert not re.search(r"\b(echo|cat|print|printf)\b[^&|;]*\$keys_file\b", line), line
        if "keys_file" in line:
            assert "DEVELOPMENT_TEAM" not in line and "xcodebuild" not in line

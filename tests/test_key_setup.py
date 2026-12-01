import importlib.util
import stat
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/configure_keys.py"
SPEC = importlib.util.spec_from_file_location("configure_keys", SCRIPT)
setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup)


def test_saves_private_env_and_preserves_other_settings(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# Existing settings\nHF_TOKEN=\nHF_PROVIDER=cerebras\nHF_MODEL_ID=Qwen/Qwen3-32B\n")
    setup.save_credentials(path, "hf_TESTONLYabc123", "TESTONLYsearch123")
    text = path.read_text()
    assert "# Existing settings" in text
    assert "HF_PROVIDER=cerebras" in text
    assert "HF_MODEL_ID=Qwen/Qwen3-32B" in text
    assert "HF_TOKEN=hf_TESTONLYabc123" in text
    assert "SERPAPI_API_KEY=TESTONLYsearch123" in text
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not list(tmp_path.glob(".env.*"))


def test_blank_input_preserves_existing_keys_and_collapses_duplicates(tmp_path):
    path = tmp_path / ".env"
    path.write_text("HF_TOKEN=hf_OLDunused\nHF_TOKEN=hf_TESTONLYabc123\nSERPAPI_API_KEY=TESTONLYsearch123\n")
    setup.save_credentials(path, "", "")
    text = path.read_text()
    assert text.count("HF_TOKEN=") == 1
    assert "hf_TESTONLYabc123" in text
    assert "TESTONLYsearch123" in text


def test_new_configuration_includes_explicit_live_model_profile(tmp_path):
    path = tmp_path / ".env"
    setup.save_credentials(path, "hf_TESTONLYabc123", "TESTONLYsearch123")
    assert "HF_MODEL_ID=Qwen/Qwen3-32B:deepinfra" in path.read_text()
    assert "HF_PROVIDER=auto" in path.read_text()


def test_invalid_input_does_not_modify_file_or_echo_value(tmp_path):
    path = tmp_path / ".env"
    original = "HF_TOKEN=hf_TESTONLYabc123\nSERPAPI_API_KEY=TESTONLYsearch123\n"
    path.write_text(original)
    malicious = "TESTONLYsearch123\nHF_PROVIDER=attacker"
    with pytest.raises(ValueError) as error:
        setup.save_credentials(path, "hf_TESTONLYabc123", malicious)
    assert malicious not in str(error.value)
    assert path.read_text() == original


def test_symlink_target_is_not_changed(tmp_path):
    target = tmp_path / "other"
    target.write_text("preserve this file")
    path = tmp_path / ".env"
    path.symlink_to(target)
    with pytest.raises(ValueError, match="symlink"):
        setup.save_credentials(path, "hf_TESTONLYabc123", "TESTONLYsearch123")
    assert target.read_text() == "preserve this file"


def test_missing_or_placeholder_values_are_rejected_before_writing(tmp_path):
    path = tmp_path / ".env"
    with pytest.raises(ValueError, match="HF_TOKEN"):
        setup.save_credentials(path, "", "TESTONLYsearch123")
    assert not path.exists()
    with pytest.raises(ValueError, match="placeholders"):
        setup.save_credentials(path, "hf_YOURTOKEN", "your_key")
    assert not path.exists()


def test_noninteractive_entrypoint_refuses_hidden_input_fallback(monkeypatch, capsys):
    monkeypatch.setattr(setup.sys.stdin, "isatty", lambda: False)
    assert setup.main() == 2
    assert "own Terminal" in capsys.readouterr().err


def test_hidden_input_warning_aborts_without_changing_file(tmp_path, monkeypatch, capsys):
    path = tmp_path / ".env"
    path.write_text("# Preserve the existing file\n")
    monkeypatch.setattr(setup, "ROOT", tmp_path)
    monkeypatch.setattr(setup.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(setup.sys.stderr, "isatty", lambda: True)

    def cannot_hide(prompt):
        raise setup.getpass.GetPassWarning("Terminal echo cannot be disabled")

    monkeypatch.setattr(setup.getpass, "getpass", cannot_hide)
    assert setup.main() == 2
    assert path.read_text() == "# Preserve the existing file\n"
    assert "could not be hidden" in capsys.readouterr().err

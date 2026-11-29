from pathlib import Path
from oc_collector.cli import build_parser, main
from oc_collector.config import CollectorConfig
from oc_collector.consent import ConsentGate


def test_cli_consent_and_pause_resume(tmp_path, monkeypatch, capsys):
    consent_file = tmp_path / "consent.json"
    toml_file = tmp_path / "collector.toml"
    toml_file.write_text(f'consent_file_path = "{consent_file.as_posix()}"\n', encoding="utf-8")

    # 1. status before consent
    rc = main(["--config", str(toml_file), "status"])
    assert rc == 0
    captured = capsys.readouterr().out
    assert "Consent Accepted:    False" in captured

    # 2. consent accept
    rc = main(["--config", str(toml_file), "consent", "--accept"])
    assert rc == 0
    gate = ConsentGate(consent_file)
    assert gate.is_consented()

    # 3. pause
    rc = main(["--config", str(toml_file), "pause"])
    assert rc == 0
    assert gate.is_paused()

    # 4. resume
    rc = main(["--config", str(toml_file), "resume"])
    assert rc == 0
    assert not gate.is_paused()

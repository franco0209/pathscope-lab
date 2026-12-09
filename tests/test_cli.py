import json
from pathlib import Path

import pytest

from pathscope.cli import main
from pathscope.synthetic import generate_campaign


@pytest.fixture(scope="module")
def campaign(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("cli")
    generate_campaign(path, seed=2, sigma_db=4.0)
    return path / "campaign.yaml"


def test_check(campaign: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(campaign)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["packets_sent"] > out["packets_received"] > 0


def test_pdr_writes_csv(campaign: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "pdr.csv"
    assert main(["pdr", str(campaign), "--bin-m", "1000", "-o", str(out)]) == 0
    assert out.read_text().startswith("sf,bin_start_m")
    assert "range at PDR 90%" in capsys.readouterr().out


def test_fit_recovers_exponent(campaign: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["fit", str(campaign)]) == 0
    captured = capsys.readouterr()
    res = json.loads(captured.out)
    assert "NOT verified" in captured.err
    assert res["censored"]["n"] == pytest.approx(2.9, abs=0.15)
    assert res["censored"]["n"] > res["ols_received_only"]["n"]


def test_missing_file_is_a_clean_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(tmp_path / "nope.yaml")]) == 1
    assert "error:" in capsys.readouterr().err


def test_pdr_prints_table_with_legacy_console_encoding(
    campaign: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io
    import sys

    buf = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(buf, encoding="cp1252"))
    assert main(["pdr", str(campaign), "--bin-m", "2000"]) == 0
    sys.stdout.flush()
    assert b"range at PDR" in buf.getvalue()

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


def test_environment_from_local_buildings_file(
    campaign: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import json

    from pathscope import load_campaign

    d = load_campaign(campaign)
    tx = d.campaign.transmitter
    h = 0.0004  # about 40 m: a building next to the transmitter
    ring = [(tx.lon + dx, tx.lat + dy) for dx, dy in [(-h, -h), (h, -h), (h, h), (-h, h), (-h, -h)]]
    payload = {
        "elements": [
            {
                "type": "way",
                "tags": {"building": "yes", "height": "9"},
                "geometry": [{"lon": x, "lat": y} for x, y in ring],
            }
        ]
    }
    f = tmp_path / "osm.json"
    f.write_text(json.dumps(payload))
    out = tmp_path / "env.csv"
    assert main(["environment", str(campaign), "--buildings", str(f), "-o", str(out)]) == 0
    assert "1 buildings" in capsys.readouterr().out
    assert "environment" in out.read_text().splitlines()[0]


def test_environment_without_file_is_a_clean_error(
    campaign: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["environment", str(campaign), "--buildings", str(tmp_path / "x.json")]) == 1
    assert "--fetch" in capsys.readouterr().err


def test_terrain_command_with_a_flat_tile(
    campaign: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import numpy as np

    from pathscope import load_campaign

    tx = load_campaign(campaign).campaign.transmitter
    lat_n, lon_w = int(np.ceil(tx.lat)), int(np.floor(tx.lon))
    name = f"{'N' if lat_n - 1 >= 0 else 'S'}{abs(lat_n - 1):02d}"
    name += f"{'E' if lon_w >= 0 else 'W'}{abs(lon_w):03d}.hgt"
    np.full(1201 * 1201, 100, dtype=">i2").tofile(tmp_path / name)
    out = tmp_path / "t.csv"
    assert main(["terrain", str(campaign), "--dem", str(tmp_path / name), "-o", str(out)]) == 0
    text = capsys.readouterr().out
    assert "terrain line of sight" in text and "100.0%" in text
    assert "terrain_los" in out.read_text().splitlines()[0]


def test_demo_writes_a_campaign_that_loads(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["demo", str(tmp_path / "d"), "--seed", "3"]) == 0
    capsys.readouterr()
    assert main(["check", str(tmp_path / "d" / "campaign.yaml")]) == 0


def test_calibrate_sensitivity_prints_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import numpy as np

    rng = np.random.default_rng(1)
    lines = ["sf,power_dbm,sent,received"]
    for p in np.arange(-131.0, -115.0, 1.0):
        k = rng.binomial(100, 1 / (1 + np.exp(-(p + 123.0) / 0.8)))
        lines.append(f"7,{p},100,{k}")
    f = tmp_path / "sweep.csv"
    f.write_text("\n".join(lines))
    assert main(["calibrate", "sensitivity", str(f)]) == 0
    out = capsys.readouterr().out
    assert "--sensitivity 7=-12" in out


def test_calibrate_power_and_bad_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "p.csv"
    f.write_text("setpoint_dbm,measured_dbm\n2,1\n8,7\n14,13\n20,19\n")
    assert main(["calibrate", "power", str(f)]) == 0
    assert "measured = 1.0000 * setpoint + -1.00 dB" in capsys.readouterr().out
    f.write_text("a,b\n1,2\n")
    assert main(["calibrate", "power", str(f)]) == 1

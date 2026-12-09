from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pathscope.api import create_app
from pathscope.synthetic import generate_campaign


def make_client(app: FastAPI) -> TestClient:
    """A client that behaves like the front end: local host and the write header."""
    return TestClient(app, base_url="http://127.0.0.1", headers={"x-pathscope": "1"})


SENS = {"7": -123.0, "9": -129.0, "12": -137.0}


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("api")
    generate_campaign(root / "demo", seed=2, sigma_db=4.0)
    (root / "outside.txt").write_text("secret")
    return root


@pytest.fixture(scope="module")
def client(root: Path) -> TestClient:
    return make_client(create_app(root))


@pytest.fixture(scope="module")
def sid(client: TestClient) -> str:
    r = client.post("/api/campaigns", json={"campaign_yaml": "demo/campaign.yaml"})
    assert r.status_code == 200
    return str(r.json()["id"])


def test_health_and_listing(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/files").json() == {"campaigns": ["demo/campaign.yaml"]}


def test_open_returns_a_summary(client: TestClient) -> None:
    r = client.post("/api/campaigns", json={"campaign_yaml": "demo/campaign.yaml"}).json()
    assert r["packets_sent"] > r["packets_received"] > 0
    assert r["spreading_factors"] == [7, 9, 12]
    assert client.get(f"/api/campaigns/{r['id']}").json()["name"] == r["name"]


@pytest.mark.parametrize("bad", ["../outside.txt", "/etc/passwd", "demo/../../x.yaml"])
def test_paths_outside_the_root_are_refused(client: TestClient, bad: str) -> None:
    r = client.post("/api/campaigns", json={"campaign_yaml": bad})
    assert r.status_code in (403, 404)
    assert "secret" not in r.text


def test_missing_file_and_unknown_session(client: TestClient) -> None:
    assert client.post("/api/campaigns", json={"campaign_yaml": "nope.yaml"}).status_code == 404
    assert client.get("/api/campaigns/doesnotexist").status_code == 404


def test_invalid_campaign_gives_issues(client: TestClient, root: Path) -> None:
    bad = root / "bad"
    bad.mkdir(exist_ok=True)
    (bad / "campaign.yaml").write_text("name: x\nfrequency_mhz: -1\n")
    r = client.post("/api/campaigns", json={"campaign_yaml": "bad/campaign.yaml"})
    assert r.status_code == 422 and r.json()["issues"]


def test_packets_geojson_is_thinned(client: TestClient, sid: str) -> None:
    r = client.get(f"/api/campaigns/{sid}/packets", params={"max_points": 100}).json()
    assert r["type"] == "FeatureCollection" and len(r["features"]) == 100 and r["thinned"]
    assert r["total"] > 100
    lon, lat = r["features"][0]["geometry"]["coordinates"]
    assert -73 < lon < -70 and -17 < lat < -16
    assert client.get(f"/api/campaigns/{sid}/packets", params={"max_points": 0}).status_code == 422


def test_pdr_with_ranges(client: TestClient, sid: str) -> None:
    r = client.get(f"/api/campaigns/{sid}/pdr", params={"bin_m": 1000}).json()
    assert {b["sf"] for b in r["bins"]} == {7, 9, 12}
    assert r["range_m"]["12"] is None  # never drops below 90 %
    assert r["range_m"]["7"] and r["range_m"]["7"] < 6000
    assert client.get(f"/api/campaigns/{sid}/pdr", params={"bin_m": -1}).status_code == 422


def test_fit_warns_about_default_sensitivities(client: TestClient, sid: str) -> None:
    r = client.post(f"/api/campaigns/{sid}/fit", json={}).json()
    assert r["warnings"] and r["censored"]["n"] > r["ols_received_only"]["n"]
    ok = client.post(f"/api/campaigns/{sid}/fit", json={"sensitivity_dbm": SENS}).json()
    assert ok["warnings"] == []
    assert ok["censored"]["n"] == pytest.approx(2.9, abs=0.2)
    assert client.post(f"/api/campaigns/{sid}/fit", json={"d0_m": 0}).status_code == 422
    assert (
        client.post(f"/api/campaigns/{sid}/fit", json={"sensitivity_dbm": {"7": -123}}).status_code
        == 422
    )


def test_path_loss_points(client: TestClient, sid: str) -> None:
    r = client.get(f"/api/campaigns/{sid}/path-loss", params={"max_points": 200}).json()
    assert len(r["received"]["distance_m"]) == 200
    assert len(r["lost"]["distance_m"]) == len(r["lost"]["max_path_loss_db"]) > 0


def test_old_sessions_are_evicted(root: Path) -> None:
    c = make_client(create_app(root))
    ids = [
        c.post("/api/campaigns", json={"campaign_yaml": "demo/campaign.yaml"}).json()["id"]
        for _ in range(10)
    ]
    assert c.get(f"/api/campaigns/{ids[0]}").status_code == 404
    assert c.get(f"/api/campaigns/{ids[-1]}").status_code == 200


def test_root_must_exist(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not a directory"):
        create_app(tmp_path / "missing")


def test_path_loss_sensitivity_query(client: TestClient, sid: str) -> None:
    r = client.get(
        f"/api/campaigns/{sid}/path-loss", params={"sensitivity": "7:-123,9:-129,12:-137"}
    ).json()
    assert r["sensitivities"] == {"7": -123.0, "9": -129.0, "12": -137.0}
    bad = client.get(f"/api/campaigns/{sid}/path-loss", params={"sensitivity": "x"})
    assert bad.status_code == 422


def test_serves_the_front_end_when_built(root: Path, tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<html>PathScope UI</html>")
    c = make_client(create_app(root, tmp_path))
    assert "PathScope UI" in c.get("/").text
    assert c.get("/api/health").json()["status"] == "ok"  # the API still wins
    assert "PathScope UI" not in make_client(create_app(root)).get("/").text


# ---------------------------------------------------------------- creating campaigns


def _upload(root: Path, **extra: str) -> dict[str, Any]:
    """Form data for ``/api/campaigns/new`` built from a synthetic campaign."""
    import json

    import yaml

    src = root / "demo"
    settings = yaml.safe_load((src / "campaign.yaml").read_text(encoding="utf-8"))
    settings.pop("files", None)
    settings["name"] = "Mi campaña 1"
    return {
        "data": {"campaign": json.dumps(settings), **extra},
        "files": {
            "tx_log": ("a.csv", (src / "tx_log.csv").read_bytes()),
            "rx_packets": ("b.csv", (src / "rx_packets.csv").read_bytes()),
            "rx_track": ("c.csv", (src / "rx_track.csv").read_bytes()),
        },
    }


def test_schema_comes_from_the_code(client: TestClient) -> None:
    r = client.get("/api/schema").json()
    assert "transmitter" in r["campaign"]["properties"]
    assert {c["name"] for c in r["tables"]["tx_log"]} >= {"seq", "t_utc", "sf", "tx_power_dbm"}


def test_new_campaign_dry_run_then_create(tmp_path: Path, root: Path) -> None:
    c = make_client(create_app(tmp_path))
    up = _upload(root)
    dry = c.post("/api/campaigns/new", data={**up["data"], "dry_run": "true"}, files=up["files"])
    assert dry.status_code == 200, dry.text
    assert dry.json()["folder"] == "mi-campana-1"
    assert not (tmp_path / "mi-campana-1").exists()

    up = _upload(root)
    made = c.post("/api/campaigns/new", data=up["data"], files=up["files"])
    assert made.status_code == 200, made.text
    assert (tmp_path / "mi-campana-1" / "campaign.yaml").is_file()
    assert "mi-campana-1/campaign.yaml" in c.get("/api/files").json()["campaigns"]
    assert not any((tmp_path / ".staging").iterdir())
    # The CLI loader accepts what the API wrote, so the folder can be rerun from the terminal.
    from pathscope.ingest import load_campaign

    load_campaign(tmp_path / "mi-campana-1" / "campaign.yaml")

    up = _upload(root)
    again = c.post("/api/campaigns/new", data=up["data"], files=up["files"])
    assert again.status_code == 409


def test_new_campaign_reports_file_problems(tmp_path: Path, root: Path) -> None:
    c = make_client(create_app(tmp_path))
    up = _upload(root)
    up["files"]["rx_packets"] = ("x.csv", b"seq;rssi_pkt_dbm\n0;-90\n")
    r = c.post("/api/campaigns/new", data=up["data"], files=up["files"])
    assert r.status_code == 422
    assert any("semicolon" in i for i in r.json()["issues"])
    assert not (tmp_path / "mi-campana-1").exists()
    assert not any((tmp_path / ".staging").iterdir())


def test_new_campaign_ignores_client_file_names(tmp_path: Path, root: Path) -> None:
    import json

    c = make_client(create_app(tmp_path))
    up = _upload(root)
    settings = json.loads(up["data"]["campaign"])
    settings["files"] = {"tx_log": "../../evil.csv"}
    up["data"]["campaign"] = json.dumps(settings)
    assert c.post("/api/campaigns/new", data=up["data"], files=up["files"]).status_code == 200
    assert not (tmp_path.parent / "evil.csv").exists()


@pytest.mark.parametrize("name", ["con", "...", "¡¿?!"])
def test_unusable_campaign_names_are_refused(tmp_path: Path, root: Path, name: str) -> None:
    import json

    c = make_client(create_app(tmp_path))
    up = _upload(root)
    settings = json.loads(up["data"]["campaign"])
    settings["name"] = name
    up["data"]["campaign"] = json.dumps(settings)
    assert c.post("/api/campaigns/new", data=up["data"], files=up["files"]).status_code == 422


def test_writes_need_the_header_and_a_local_host(tmp_path: Path, root: Path) -> None:
    app = create_app(tmp_path)
    up = _upload(root)
    no_header = TestClient(app, base_url="http://127.0.0.1")
    r = no_header.post("/api/campaigns/new", data=up["data"], files=up["files"])
    assert r.status_code == 403
    assert no_header.get("/api/health").status_code == 200  # reading needs no header
    rebinding = TestClient(app, base_url="http://evil.example", headers={"x-pathscope": "1"})
    assert rebinding.get("/api/health").status_code == 403
    assert not (tmp_path / "mi-campana-1").exists()


def test_unfinished_uploads_are_not_listed_or_kept(tmp_path: Path) -> None:
    leftover = tmp_path / ".staging" / "abc"
    leftover.mkdir(parents=True)
    (leftover / "campaign.yaml").write_text("x")
    c = make_client(create_app(tmp_path))
    assert c.get("/api/files").json()["campaigns"] == []
    assert not leftover.exists()

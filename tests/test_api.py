from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pathscope.api import create_app
from pathscope.synthetic import generate_campaign

SENS = {"7": -123.0, "9": -129.0, "12": -137.0}


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("api")
    generate_campaign(root / "demo", seed=2, sigma_db=4.0)
    (root / "outside.txt").write_text("secret")
    return root


@pytest.fixture(scope="module")
def client(root: Path) -> TestClient:
    return TestClient(create_app(root))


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
    c = TestClient(create_app(root))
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
    c = TestClient(create_app(root, tmp_path))
    assert "PathScope UI" in c.get("/").text
    assert c.get("/api/health").json()["status"] == "ok"  # the API still wins
    assert "PathScope UI" not in TestClient(create_app(root)).get("/").text

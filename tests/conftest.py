from pathlib import Path

import pytest

from pathscope.synthetic import generate_campaign


@pytest.fixture
def campaign_dir(tmp_path: Path) -> Path:
    """A small synthetic campaign (50 m to 2 km) written to a temporary directory."""
    generate_campaign(tmp_path, end_distance_m=2000.0, seed=3)
    return tmp_path

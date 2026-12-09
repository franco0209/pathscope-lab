import numpy as np
import pytest

from pathscope import FreeSpace


def test_known_value_915mhz_1km() -> None:
    # 32.44 + 20·log10(915) = 91.67 dB a 1 km
    assert FreeSpace(915.0).predict(1000.0) == pytest.approx(91.67, abs=0.01)


def test_doubling_distance_adds_6db() -> None:
    fs = FreeSpace(915.0)
    assert fs.predict(2000.0) - fs.predict(1000.0) == pytest.approx(6.0206, abs=1e-3)


def test_rejects_nonpositive_distance() -> None:
    with pytest.raises(ValueError):
        FreeSpace(915.0).predict(np.array([0.0, 10.0]))

# `pathscope.models`

Path loss models. Each model is a small, immutable object that predicts path loss in dB for a
given distance.

## `FreeSpace`

```python
from pathscope import FreeSpace

FreeSpace(freq_mhz=915.0).predict(1000.0)   # 91.67 dB
```

Free-space path loss (Friis):

```
PL(d) = 32.44 + 20·log10(d_km) + 20·log10(f_MHz)
```

| | |
|---|---|
| **Parameters** | `freq_mhz`: carrier frequency in MHz |
| **`predict(distance_m)`** | Distance(s) in meters, scalar or array-like; returns a NumPy array of dB |
| **Raises** | `ValueError` if any distance is not positive |
| **Validity** | Unobstructed line of sight, far field |

Free space is the reference lower bound: doubling the distance adds about 6.02 dB. Measured loss
in urban environments is typically well above it.

## Contract for new models

Every model added under `pathscope.models` is expected to:

- expose `predict(distance_m)` returning dB as a NumPy array;
- document its source (paper, standard) and its **range of validity** (frequency, distance,
  antenna heights) in its docstring and on this page;
- be tested against values published in its source, or hand-computed.

A formal `validity()` interface, used to warn when a model is applied outside its range, is
planned (see the [roadmap](../roadmap.md)).

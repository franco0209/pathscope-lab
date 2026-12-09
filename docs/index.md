# PathScope documentation

PathScope analyzes path loss measurement campaigns for LoRa and other sub-GHz links.

| Document | Contents |
|---|---|
| [Architecture](architecture.md) | Design principles and package layout |
| [Roadmap](roadmap.md) | Planned modules and phases |
| [`models`](modules/models.md) | Path loss models and the validity-range contract |
| [`fit`](modules/fit.md) | Log-distance model fitting |
| [`synthetic`](modules/synthetic.md) | Synthetic data generation |

Conventions used throughout:

- Distances are in **meters**, frequencies in **MHz**, path loss and power in **dB / dBm**.
- Logarithms are base 10.
- Functions accept array-like inputs and return NumPy arrays.

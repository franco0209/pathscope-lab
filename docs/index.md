# PathScope documentation

PathScope analyzes path loss measurement campaigns for LoRa and other sub-GHz links.

| Document | Contents |
|---|---|
| [Architecture](architecture.md) | Design principles and package layout |
| [Data format](data-format.md) | The campaign files; the specification for the firmware |
| [Roadmap](roadmap.md) | Planned modules and phases |
| [References](references.md) | Sources of every formula and what is not yet verified |
| [`schema`](modules/schema.md) | Campaign configuration and table schemas |
| [`ingest`](modules/ingest.md) | Loading, validating and joining a campaign |
| [`link`](modules/link.md) | Link budget and path loss |
| [`preprocess`](modules/preprocess.md) | RSSI correction and spatial averaging |
| [`evaluate`](modules/evaluate.md) | Model comparison and spatial cross-validation |
| [`models`](modules/models.md) | Path loss models and the validity-range contract |
| [`fit`](modules/fit.md) | Log-distance model fitting |
| [`synthetic`](modules/synthetic.md) | Synthetic data generation |

Conventions used throughout:

- Distances are in **meters**, frequencies in **MHz**, path loss and power in **dB / dBm**.
- Logarithms are base 10.
- Functions accept array-like inputs and return NumPy arrays.

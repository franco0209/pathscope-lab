# `pathscope.schema`

Single source of truth for the campaign formats. The human-readable description is in
[data-format.md](../data-format.md); this module is what enforces it.

## `Campaign`

Pydantic model of `campaign.yaml` (immutable, unknown keys rejected).

```python
from pathscope import Campaign

campaign = Campaign.from_yaml("my-campaign/campaign.yaml")
campaign.frequency_mhz
campaign.transmitter.antenna_height_m
```

Sub-models: `Transmitter`, `Receiver` and `Files`. Latitude and longitude are range-checked,
antenna heights must be positive and cable losses cannot be negative.

`Campaign.from_yaml` raises `DataValidationError` if the file is missing, is not valid YAML, or
does not match the model. The messages include the path of the offending field, for example
`transmitter.lat: Input should be greater than or equal to -90`.

## `DataValidationError`

Subclass of `ValueError`. Attributes:

- `source`: the file the problem was found in;
- `issues`: list of messages, one per problem.

The string form shows up to 20 issues and a count of the rest.

## Table schemas

`TX_LOG_COLUMNS`, `RX_PACKETS_COLUMNS` and `RX_TRACK_COLUMNS` are tuples of `Column` objects
(`name`, `kind`, `required`, `minimum`, `maximum`, `doc`). `ingest` validates every CSV against
them, so adding a column or tightening a range is a one-line change here.

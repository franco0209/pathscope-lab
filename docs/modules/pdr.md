# pdr

Packet delivery ratio against distance, per spreading factor.

- `pdr_by_distance(packets, bin_m=500, by_sf=True, min_packets=1, confidence=0.95)` counts
  *transmitted* packets that have a position, so lost and CRC-failed packets are included.
  Each bin has a Wilson score interval (`pdr_low`, `pdr_high`).
- `pdr_range_m(table, threshold=0.9)` returns the distance where PDR first falls below the
  threshold (linear interpolation between bin centres) for a single-SF table, or `None` if the
  range is not observed.
- `wilson_interval(successes, trials, confidence)` is the underlying interval.

Packets without a GPS position are excluded, because their distance is unknown.

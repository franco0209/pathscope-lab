# calibration

Statistics on bench measurements. Nothing here assumes what a chip does: you measure, it fits.

| Function | Input | Result |
|---|---|---|
| `fit_power_calibration(setpoint, measured)` | Power set on the radio and power measured at its output (spectrum analyzer, SDR) | slope, offset, residual |
| `apply_power_calibration(packets, cal)` | Packets with `tx_power_dbm` | The measured power replaces the setpoint; the original stays in `tx_power_setpoint_dbm` |
| `cable_loss_db(without, with_cable)` | Repeated measurements | loss and its standard error |
| `fit_rssi_calibration(true, reported, linear_range_dbm=(lo, hi))` | Power injected into the receiver and the RSSI it reports | slope and offset in the linear region |
| `sensitivity_from_sweep(power, sent, received)` | A packet delivery sweep with a conducted, attenuated signal | sensitivity and 95 % interval |
| `sensitivity_table(table)` | The same for every SF of a table | one result per SF |

## Sensitivity: which PDR?

The sweep is fitted with a logistic curve by binomial maximum likelihood. The default target is
**PDR = 0.5**, because the censored fit treats reception as "power above a threshold" and the 50 %
point is the unbiased threshold for that approximation. Datasheets quote sensitivity at a packet
error rate of 1 % or 10 %, which is several dB higher. Do not mix the two: if you take a datasheet
value, say that it is at 10 % PER and expect the censored fit to be biased by that gap.

The sweep must cross the transition (a level below 20 % PDR and one above 80 %), and a few
levels inside it, with enough packets per level (100 or more) for the interval to mean something.
Measure it conducted (cable and attenuators, no antennas), once per SF and bandwidth.

## Command line

```bash
pathscope calibrate sensitivity sweep.csv     # columns: sf,power_dbm,sent,received
pathscope calibrate power power.csv           # columns: setpoint_dbm,measured_dbm
```

The first prints the result per SF and a ready line `--sensitivity 7=-123.4 9=-129.0 ...` for
`fit` and `report`. A power calibration is applied from Python with `apply_power_calibration`;
the CLI does not apply it yet.

Validated on synthetic sweeps (known truth, interval coverage checked). Not yet used on a real
bench.

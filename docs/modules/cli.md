# cli

`pathscope check campaign.yaml` validates the campaign and prints a summary.
`pathscope pdr campaign.yaml [--bin-m 500] [--threshold 0.9] [-o table.csv]` prints PDR per distance
bin and SF, and the range where PDR drops below the threshold.
`pathscope fit campaign.yaml [--rssi-method ...] [--sensitivity 7=-123 ...]` prints the censored
and the received-only least-squares log-distance fits as JSON. Without `--sensitivity` it uses
typical, unverified SX126x values and warns on stderr.

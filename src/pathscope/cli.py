"""Command line interface: ``pathscope check | pdr | fit``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import polars as pl

from pathscope.ingest import CampaignData, load_campaign
from pathscope.pdr import pdr_by_distance, pdr_range_m
from pathscope.pipeline import fit_both, parse_sensitivity, prepare_packets
from pathscope.report import build_report
from pathscope.schema import DataValidationError


def _summary(data: CampaignData) -> dict[str, object]:
    p = data.packets
    return {
        "campaign": data.campaign.name,
        "frequency_mhz": data.campaign.frequency_mhz,
        "packets_sent": data.n_sent,
        "packets_received": data.n_received,
        "packets_without_position": data.n_without_position,
        "spreading_factors": sorted(p["sf"].unique().to_list()),
        "max_distance_m": p["distance_m"].max(),
    }


def _cmd_check(args: argparse.Namespace) -> int:
    data = load_campaign(args.campaign)
    print(json.dumps(_summary(data), indent=2))
    return 0


def _cmd_pdr(args: argparse.Namespace) -> int:
    data = load_campaign(args.campaign)
    table = pdr_by_distance(
        data.packets, bin_m=args.bin_m, min_packets=args.min_packets, by_sf=not args.all_sf
    )
    if args.output:
        table.write_csv(args.output)
        print(f"wrote {args.output}")
    else:
        with pl.Config(tbl_rows=200, tbl_cols=20):
            print(table)
    groups = [(None, table)] if args.all_sf else list(table.group_by("sf", maintain_order=True))
    for key, sub in groups:
        sf = None if key is None else key[0]
        r = pdr_range_m(sub, args.threshold)
        label = "all SF" if sf is None else f"SF{sf}"
        shown = "not observed" if r is None else f"{r:.0f} m"
        print(f"range at PDR {args.threshold:.0%} ({label}): {shown}")
    return 0


def _cmd_fit(args: argparse.Namespace) -> int:
    data = load_campaign(args.campaign)
    p = prepare_packets(data, args.rssi_method, parse_sensitivity(args.sensitivity))
    tobit, ols = fit_both(p, args.d0_m)
    result = {
        "d0_m": args.d0_m,
        "rssi_method": args.rssi_method,
        "censored": {
            "pl0_db": tobit.pl0_db,
            "n": tobit.n,
            "sigma_db": tobit.sigma_db,
            "std_err_n": tobit.std_err_n,
            "n_samples": tobit.n_samples,
            "n_censored": tobit.n_censored,
        },
        "ols_received_only": {"pl0_db": ols.pl0_db, "n": ols.n, "sigma_db": ols.sigma_db},
    }
    print(json.dumps(result, indent=2))
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    files = build_report(
        args.campaign,
        args.output,
        rssi_method=args.rssi_method,
        sensitivity_dbm=parse_sensitivity(args.sensitivity),
        bin_m=args.bin_m,
    )
    for f in files:
        print(f)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pathscope", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_: str) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("campaign", type=Path, help="path to campaign.yaml")
        return sp

    add("check", "validate a campaign and print a summary").set_defaults(func=_cmd_check)

    sp = add("pdr", "packet delivery ratio versus distance")
    sp.add_argument("--bin-m", type=float, default=500.0, help="distance bin size (default 500)")
    sp.add_argument("--min-packets", type=int, default=1, help="drop bins with fewer packets")
    sp.add_argument("--threshold", type=float, default=0.9, help="PDR for the range (default 0.9)")
    sp.add_argument("--all-sf", action="store_true", help="pool all spreading factors")
    sp.add_argument("-o", "--output", type=Path, help="write the table to this CSV")
    sp.set_defaults(func=_cmd_pdr)

    sp = add("fit", "fit the log-distance model (censored and least squares)")
    sp.add_argument(
        "--rssi-method",
        choices=["raw", "snr_rule", "power_subtraction", "chip_signal"],
        default="power_subtraction",
    )
    sp.add_argument("--d0-m", type=float, default=1.0, help="reference distance (default 1)")
    sp.add_argument(
        "--sensitivity", nargs="+", metavar="SF=dBm", help="receiver sensitivity per SF"
    )
    sp.set_defaults(func=_cmd_fit)

    sp = add("report", "write all figures, tables and a GeoPackage into a folder")
    sp.add_argument("-o", "--output", type=Path, required=True, help="output folder")
    sp.add_argument("--bin-m", type=float, default=500.0, help="PDR distance bin (default 500)")
    sp.add_argument(
        "--rssi-method",
        choices=["raw", "snr_rule", "power_subtraction", "chip_signal"],
        default="power_subtraction",
    )
    sp.add_argument("--sensitivity", nargs="+", metavar="SF=dBm")
    sp.set_defaults(func=_cmd_report)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        return int(args.func(args))
    except (DataValidationError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

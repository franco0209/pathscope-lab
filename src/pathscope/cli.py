"""Command line interface: the ``pathscope`` command."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Never

import polars as pl

from pathscope.calibration import fit_power_calibration, sensitivity_table
from pathscope.environment import add_environment, fetch_buildings
from pathscope.ingest import CampaignData, load_campaign
from pathscope.pdr import pdr_by_distance, pdr_range_m
from pathscope.pipeline import fit_both, parse_sensitivity, prepare_packets
from pathscope.report import build_report
from pathscope.schema import DataValidationError
from pathscope.terrain import Dem, add_terrain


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


def _cmd_demo(args: argparse.Namespace) -> int:
    from pathscope.synthetic import generate_campaign

    yaml_path = generate_campaign(args.directory, seed=args.seed, sigma_db=args.sigma_db)
    print(yaml_path)
    return 0


def _cmd_calibrate(args: argparse.Namespace) -> int:
    table = pl.read_csv(args.file)
    if args.kind == "sensitivity":
        results = sensitivity_table(table, target_pdr=args.target_pdr)
        for r in results:
            print(
                f"SF{r.sf}: {r.power_dbm:.1f} dBm (95% CI {r.ci_low_dbm:.1f} to "
                f"{r.ci_high_dbm:.1f}), transition width {r.width_db:.1f} dB"
            )
        flags = " ".join(f"{r.sf}={r.power_dbm:.1f}" for r in results)
        print(f"\nfor fit/report: --sensitivity {flags}")
    else:
        if not {"setpoint_dbm", "measured_dbm"} <= set(table.columns):
            raise ValueError("the file needs the columns setpoint_dbm and measured_dbm")
        cal = fit_power_calibration(table["setpoint_dbm"], table["measured_dbm"])
        print(
            f"measured = {cal.slope:.4f} * setpoint + {cal.offset_db:.2f} dB "
            f"(residual {cal.residual_std_db:.2f} dB, {cal.n} points)"
        )
        if abs(cal.slope - 1) > 0.05:
            print("warning: the slope is not close to 1; an offset alone does not describe it")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn

        from pathscope.api import create_app, default_web_dir
    except ImportError as exc:
        raise ValueError("the API needs extra packages: pip install 'pathscope[api]'") from exc
    web = args.web if args.web else default_web_dir()
    app = create_app(args.root, web)
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print(
        f"PathScope: http://{shown}:{args.port}/  (campaigns in {Path(args.root).resolve()})"
        if web
        else f"API only (no front end built): http://{shown}:{args.port}/docs"
    )
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print(
            "warning: the API has no authentication; do not expose it to a network", file=sys.stderr
        )
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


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


def _cmd_environment(args: argparse.Namespace) -> int:
    data = load_campaign(args.campaign)
    p = data.packets.filter(pl.col("has_position"))
    cache: Path = args.buildings
    if args.fetch:
        pad = args.pad_m / 111_000.0
        buildings = fetch_buildings(
            float(p["lat"].min()) - pad,  # type: ignore[arg-type]
            float(p["lon"].min()) - pad,  # type: ignore[arg-type]
            float(p["lat"].max()) + pad,  # type: ignore[arg-type]
            float(p["lon"].max()) + pad,  # type: ignore[arg-type]
            cache,
        )
    else:
        buildings = fetch_buildings(0, 0, 0, 0, cache) if cache.is_file() else _no_file(cache)
    env = add_environment(data.packets, buildings, radius_m=args.radius_m)
    summary = (
        env.filter(pl.col("has_position"))
        .group_by("environment")
        .agg(
            pl.len().alias("n_packets"),
            pl.col("mean_height_m").mean().alias("mean_height_m"),
            pl.col("height_known_fraction").mean().alias("height_known_fraction"),
        )
        .sort("environment")
    )
    print(f"{len(buildings)} buildings, radius {args.radius_m:g} m")
    with pl.Config(tbl_rows=20):
        print(summary)
    if args.output:
        env.write_csv(args.output)
        print(f"wrote {args.output}")
    return 0


def _cmd_terrain(args: argparse.Namespace) -> int:
    data = load_campaign(args.campaign)
    c = data.campaign
    dem = Dem.from_hgt(args.dem)
    out = add_terrain(
        data.packets,
        dem,
        (c.transmitter.lat, c.transmitter.lon),
        c.frequency_mhz,
        c.transmitter.antenna_height_m,
        c.receiver.antenna_height_m,
        k_factor=args.k_factor,
    )
    ok = out.filter(pl.col("terrain_los").is_not_null())
    print(f"{ok.height} of {out.height} packets have terrain data")
    if ok.height:
        los_share = float(ok["terrain_los"].cast(pl.Float64).mean())  # type: ignore[arg-type]
        clear_share = float((ok["fresnel_ratio"] >= 0.6).cast(pl.Float64).mean())  # type: ignore[arg-type]
        print(f"terrain line of sight: {los_share:.1%} of the covered packets")
        print(f"first Fresnel zone clear (ratio >= 0.6): {clear_share:.1%}")
        print("note: a DEM has no buildings or trees; this is terrain only")
    if args.output:
        out.write_csv(args.output)
        print(f"wrote {args.output}")
    return 0


def _no_file(path: Path) -> Never:
    raise ValueError(f"{path} not found; download it with --fetch")


def _cmd_report(args: argparse.Namespace) -> int:
    buildings = None
    if args.buildings:
        buildings = (
            fetch_buildings(0, 0, 0, 0, args.buildings)
            if args.buildings.is_file()
            else _no_file(args.buildings)
        )
    files = build_report(
        args.campaign,
        args.output,
        rssi_method=args.rssi_method,
        sensitivity_dbm=parse_sensitivity(args.sensitivity),
        bin_m=args.bin_m,
        buildings=buildings,
        street_width_m=args.street_width_m,
        building_separation_m=args.building_separation_m,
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

    sp = sub.add_parser("demo", help="write a synthetic campaign (no hardware needed)")
    sp.add_argument("directory", type=Path, help="folder to create")
    sp.add_argument("--seed", type=int, default=0)
    sp.add_argument("--sigma-db", type=float, default=4.0, help="shadowing (default 4)")
    sp.set_defaults(func=_cmd_demo)

    sp = sub.add_parser("calibrate", help="calibration from bench measurements (CSV)")
    sp.add_argument("kind", choices=["sensitivity", "power"])
    sp.add_argument(
        "file",
        type=Path,
        help="sensitivity: sf,power_dbm,sent,received; power: setpoint_dbm,measured_dbm",
    )
    sp.add_argument("--target-pdr", type=float, default=0.5, help="default 0.5 (see docs)")
    sp.set_defaults(func=_cmd_calibrate)

    sp = sub.add_parser("serve", help="start the local HTTP API (needs pathscope[api])")
    sp.add_argument("--root", type=Path, default=Path("."), help="folder campaigns are read from")
    sp.add_argument("--web", type=Path, help="compiled front end (default: web/dist if built)")
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8000)
    sp.set_defaults(func=_cmd_serve)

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

    sp = add("environment", "classify packet positions from OSM building footprints")
    sp.add_argument("--buildings", type=Path, required=True, help="Overpass JSON file (cache)")
    sp.add_argument(
        "--fetch", action="store_true", help="download it first (sends the area to Overpass)"
    )
    sp.add_argument(
        "--pad-m", type=float, default=300.0, help="margin around the route for --fetch"
    )
    sp.add_argument("--radius-m", type=float, default=100.0, help="circle radius (default 100)")
    sp.add_argument("-o", "--output", type=Path, help="write the packets with environment to CSV")
    sp.set_defaults(func=_cmd_environment)

    sp = add("terrain", "terrain line of sight and Fresnel clearance from an SRTM .hgt tile")
    sp.add_argument("--dem", type=Path, required=True, help="SRTM tile, for example S17W072.hgt")
    sp.add_argument("--k-factor", type=float, default=4 / 3, help="effective earth radius factor")
    sp.add_argument("-o", "--output", type=Path, help="write the packets with terrain to CSV")
    sp.set_defaults(func=_cmd_terrain)

    sp = add("report", "write all figures, tables and a GeoPackage into a folder")
    sp.add_argument("-o", "--output", type=Path, required=True, help="output folder")
    sp.add_argument("--bin-m", type=float, default=500.0, help="PDR distance bin (default 500)")
    sp.add_argument(
        "--rssi-method",
        choices=["raw", "snr_rule", "power_subtraction", "chip_signal"],
        default="power_subtraction",
    )
    sp.add_argument("--sensitivity", nargs="+", metavar="SF=dBm")
    sp.add_argument(
        "--buildings", type=Path, help="Overpass JSON file: adds the by-environment table"
    )
    sp.add_argument("--street-width-m", type=float, default=20.0, help="COST-231 WI w")
    sp.add_argument("--building-separation-m", type=float, default=40.0, help="COST-231 WI b")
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

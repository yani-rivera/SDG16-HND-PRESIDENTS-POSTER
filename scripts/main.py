"""Honduran presidents: ranked timeline -> era -> birthplace on the map.

Usage (from the project root):
    python scripts/main.py                      # uses config/config.json
    python scripts/main.py --input my.xlsx      # override the input file
    python scripts/main.py --config other.json  # paths inside stay relative to the project root
"""
import argparse
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import draw
import nodes
import provenance
import validate
from paths import load_config
from geography import MapFrame, countries_needed
from loader import COLLECTIVE_KEY, UNKNOWN_KEY, era_order, load_terms, mark_collective


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--config", help="default: config/config.json")
    p.add_argument("--input", help="override config 'input'")
    p.add_argument("--output", help="override config 'output'")
    return p.parse_args()


def main():
    args = parse_args()
    cfg, config_path, out_override = load_config(args)  # chdir to the project root
    if out_override:
        cfg["output"] = out_override
        cfg["provenance"] = str(Path(out_override).with_suffix(".provenance.json"))

    st, lay = cfg["style"], cfg["layout"]
    plt.rcParams["font.family"] = st["font"]
    fig_wh = tuple(cfg["figsize"])

    in_path = Path(cfg["input"]).resolve()
    print(f"Input: {in_path} (modified {datetime.fromtimestamp(in_path.stat().st_mtime):%Y-%m-%d %H:%M})")
    df = load_terms(cfg)
    check_path = Path(cfg.get("geocode_check", "output/geocode_check.csv"))
    check_path.parent.mkdir(parents=True, exist_ok=True)
    validate.report(validate.check(df, cfg), check_path)  # on the original coordinates
    df = nodes.assign(df, cfg)                             # then move births to department nodes
    frame = MapFrame(countries_needed(df, cfg), cfg, fig_wh)

    df["dest_x"], df["dest_y"] = lay["unknown_xy"]
    ok = df.has_xy
    xy = frame.project(df.loc[ok, "lon"], df.loc[ok, "lat"])
    df.loc[ok, "dest_x"], df.loc[ok, "dest_y"] = xy[:, 0], xy[:, 1]
    for country, spec in lay.get("offmap", {}).items():
        sel = df.country.fillna("").str.strip().str.lower() == country.lower()
        if sel.any():
            df.loc[sel, "dest_x"], df.loc[sel, "dest_y"] = spec["xy"]
            df.loc[sel, "birthplace"] = spec["label"]
            df.loc[sel, "place_label"] = spec["label"]
            df.loc[sel, "place_key"] = spec["label"]
    df = mark_collective(df, lay.get("collective"))
    out_of_frame = df[(df.dest_x < 0) | (df.dest_x > 1) | (df.dest_y < 0) | (df.dest_y > 1)]
    if len(out_of_frame):
        print("Warning: these birthplaces fall outside the map (lat/lon swapped, or a country without an outline?):")
        print(out_of_frame[["seq", "name", "birthplace", "country", "lat", "lon"]].to_string(index=False))

    eras = era_order(df)
    colors = draw.era_colors(eras, st["era_palette"])

    fig = plt.figure(figsize=fig_wh, facecolor=st["paper"])
    ax = fig.add_axes([0, 0, 1, 1], facecolor=st["paper"])
    draw.basemap(ax, frame, cfg["home_country"], st)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.set_aspect("auto"); ax.axis("off")

    starts, _ = draw.timeline(ax, df, lay, st, colors)
    slots, unit = draw.era_column(ax, df, eras, lay, st)
    draw.ribbons(ax, df, starts, slots, colors, unit)
    draw.place_nodes(ax, df, lay, st, cfg["text"])
    draw.titles(ax, cfg["text"], st)
    draw.era_legend(ax, eras, colors, st)

    out = Path(cfg["output"])
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=cfg["dpi"], facecolor=st["paper"])
    provenance.write(provenance.record("main.py", cfg, config_path, len(df), out), cfg["provenance"])

    n_coll = int((df.place_key == COLLECTIVE_KEY).sum())
    n_unknown = int((df.place_key == UNKNOWN_KEY).sum())
    print(f"{len(df)} terms, {len(eras)} eras, {n_coll} collective, {n_unknown} unknown birthplace -> {out}")


if __name__ == "__main__":
    main()

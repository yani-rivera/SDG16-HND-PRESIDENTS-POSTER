"""The flow-map poster as an interactive web page: same layout, same geometry, in SVG.

Usage (from the project root):
    python scripts/make_web.py                      # uses config/config.json
    python scripts/make_web.py --config other.json --input my.xlsx

Every position is computed with the poster's own rules (timeline from draw.timeline, era
column from draw.era_column, ribbons from geography.bezier, nodes from draw.place_nodes,
the map from geography.MapFrame), so the page matches presidentes_flowmap.png line for
line. On the page you can tap a name, a ribbon, a place or an era to light up only those
ribbons, zoom in to read and search a name (no data download: the data lives on Zenodo).

Output (config "web"):
    output/web/index.html              one self-contained page, no external resources
    output/web/index.provenance.json   script version, inputs and their SHA-256
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import nodes
from geography import MapFrame, bezier, countries_needed
from loader import era_order, load_terms, mark_collective
import provenance
from paths import load_config
from web_template import render_page

def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--config", help="default: config/config.json")
    p.add_argument("--input", help="override config 'input'")
    p.add_argument("--output", help="override config web.output")
    return p.parse_args()


def _iso(d):
    return None if pd.isna(d) else d.strftime("%Y-%m-%d")


def _txt(v):
    return None if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)


class Page:
    """Figure units (0-1, y up) -> SVG units (y down); points (pt) -> SVG units."""

    def __init__(self, fig_wh, width=1350.0):
        self.W = width
        self.H = width * fig_wh[1] / fig_wh[0]
        self.u_per_pt = width / (fig_wh[0] * 72.0)

    def x(self, fx):
        return round(float(fx) * self.W, 2)

    def y(self, fy):
        return round((1.0 - float(fy)) * self.H, 2)

    def pt(self, v):
        return round(float(v) * self.u_per_pt, 3)

    def path(self, xs, ys):
        return "M" + "L".join(f"{self.x(a)},{self.y(b)}" for a, b in zip(xs, ys))


def layout_terms(cfg):
    """The same steps as main.py, keeping the original birthplace for the detail card."""
    lay = cfg["layout"]
    df = load_terms(cfg)
    df["birthplace_orig"] = df["birthplace"]
    df["department_orig"] = df["department"]
    df = nodes.assign(df, cfg)
    frame = MapFrame(countries_needed(df, cfg), cfg, tuple(cfg["figsize"]))
    df["dest_x"], df["dest_y"] = lay["unknown_xy"]
    ok = df.has_xy
    xy = frame.project(df.loc[ok, "lon"], df.loc[ok, "lat"])
    df.loc[ok, "dest_x"], df.loc[ok, "dest_y"] = xy[:, 0], xy[:, 1]
    for country, spec in lay.get("offmap", {}).items():
        sel = df.country.fillna("").str.strip().str.lower() == country.lower()
        if sel.any():
            df.loc[sel, "dest_x"], df.loc[sel, "dest_y"] = spec["xy"]
            df.loc[sel, "place_label"] = spec["label"]
            df.loc[sel, "place_key"] = spec["label"]
    df = mark_collective(df, lay.get("collective"))
    return df, frame


def build_svg_data(cfg):
    lay, st, text = cfg["layout"], cfg["style"], cfg["text"]
    df, frame = layout_terms(cfg)
    pg = Page(tuple(cfg["figsize"]))
    eras = era_order(df)
    pal = st["era_palette"]
    era_color = {e: pal[i % len(pal)] for i, e in enumerate(eras)}
    era_idx = {e: i for i, e in enumerate(eras)}

    # timeline (draw.timeline)
    (tx0, tx1), (y0, y1) = lay["timeline_x"], lay["y_range"]
    years = df.took_office.dt.year + df.took_office.dt.dayofyear / 366
    ymin, ymax = np.floor(years.min() / 10) * 10, np.ceil(years.max() / 10) * 10
    ys = np.linspace(y1, y0, len(df))
    xs = tx0 + (years - ymin) / (ymax - ymin) * (tx1 - tx0)
    end_x = tx1 + 0.01
    grid = {"years": [], "rows": [pg.y(y) for y in ys], "tx0": pg.x(tx0), "tx1": pg.x(tx1),
            "y0": pg.y(y0), "y1": pg.y(y1)}
    for dec in np.arange(ymin, ymax + 1, lay.get("year_step", 50)):
        gx = tx0 + (dec - ymin) / (ymax - ymin) * (tx1 - tx0)
        grid["years"].append({"x": pg.x(gx), "ty": pg.y(y0 - 0.015), "label": str(int(dec))})

    # era column (draw.era_column)
    x_era = lay["era_x"]
    gap = 0.012
    unit = ((y1 - y0) - gap * (len(eras) - 1)) / len(df)
    slots, top, era_bars = {}, y1, []
    for era in eras:
        members = df[df.era == era].sort_values(["dest_y", "seq"], ascending=[False, True])
        h = unit * len(members)
        era_bars.append({"i": era_idx[era], "x": pg.x(x_era), "y0": pg.y(top), "y1": pg.y(top - h),
                         "tx": pg.x(x_era + 0.007), "ty": pg.y(top - h / 2), "label": era.upper()})
        for i, idx in enumerate(members.index):
            slots[idx] = (x_era, top - unit * (i + 0.5))
        top -= h + gap

    # ribbons (draw.ribbons) and one record per term
    lw = float(np.clip(unit * 300, 0.6, 4))
    terms = []
    for (idx, r), y, x in zip(df.iterrows(), ys, xs):
        bx1, by1 = bezier((end_x, y), slots[idx])
        sx, sy = slots[idx]
        bx2, by2 = bezier((sx + 0.003, sy), (r.dest_x, r.dest_y), pull=0.6)
        name = _txt(r["name"])
        days = None if pd.isna(r.days) else int(r.days)
        terms.append({
            "seq": int(r.seq), "name": name, "era": _txt(r.era), "e": era_idx[r.era],
            "took": _iso(r.took_office), "left": _iso(r.left_office), "days": days,
            "status": _txt(r.status), "party": _txt(r.party), "defacto": bool(r.is_defacto),
            "birthplace": _txt(r.birthplace_orig), "department": _txt(r.department_orig),
            "country": _txt(r.country), "place": r.place_key,
            "label": f"{int(r.seq)}  {name}" if lay["show_names"] else str(int(r.seq)),
            "ny": pg.y(y), "dx": pg.x(x),
            "dr": pg.pt(np.sqrt(np.sqrt(max(days or 1, 1)) * 1.6) / 2),
            "p1": pg.path(bx1, by1), "p2": pg.path(bx2, by2),
        })
    per_person = pd.Series([t["name"] for t in terms]).value_counts().to_dict()
    for t in terms:
        t["terms_total"] = int(per_person.get(t["name"], 1))

    # place nodes (draw.place_nodes)
    counts = df.groupby("place_key").agg(n=("seq", "size"), x=("dest_x", "first"),
                                         y=("dest_y", "first"), label=("place_label", "first"))
    offsets = lay.get("label_offsets", {})
    fig_w_in = cfg["figsize"][0]
    places = []
    for key, p in counts.iterrows():
        size = 10 + p.n * 14
        gap_f = (size ** 0.5) / 2 / 72 / fig_w_in + 0.002
        spec = offsets.get(p.label, [gap_f, 0.0])
        places.append({"key": key, "label": p.label, "n": int(p.n),
                       "x": pg.x(p.x), "y": pg.y(p.y), "r": pg.pt(size ** 0.5 / 2),
                       "lx": pg.x(p.x + spec[0]), "ly": pg.y(p.y + spec[1]),
                       "anchor": "end" if len(spec) > 2 and spec[2] == "right" else "start"})

    # basemap (geography.MapFrame, already in figure units)
    shapes = []
    for r in frame.gdf.itertuples():
        d = ""
        for poly in getattr(r.geometry, "geoms", [r.geometry]):
            for ring in [poly.exterior, *poly.interiors]:
                cx, cy = ring.coords.xy
                d += pg.path(cx, cy) + "Z"
        shapes.append({"home": r.country == cfg["home_country"], "d": d})

    wcfg = cfg.get("web", {})
    return {
        "W": pg.W, "H": round(pg.H, 1), "fonts": {k: pg.pt(v) for k, v in st["fonts"].items()},
        "lw": pg.pt(lw), "dash": [pg.pt(2 * lw), pg.pt(1.5 * lw)], "erabar": pg.pt(2.5),
        "halo": pg.pt(st.get("halo", {}).get("width", 2.5)),
        "eras": [{"name": e, "color": era_color[e]} for e in eras],
        "grid": grid, "era_bars": era_bars, "terms": terms, "places": places, "shapes": shapes,
        "legend": [{"i": era_idx[e], "x": pg.x(0.55), "x2": pg.x(0.565), "tx": pg.x(0.57),
                    "y": pg.y(0.90 - i * 0.016)} for i, e in enumerate(eras)],
        "title": wcfg.get("title", text["title"]), "subtitle": text["subtitle"],
        "intro": wcfg.get("intro", ""), "credits": text["credits"],
        "sources": wcfg.get("sources", []),
        "titlepos": {"x": pg.x(0.02), "ty": pg.y(0.965), "sy": pg.y(0.945),
                     "cx": pg.x(0.99), "cy": pg.y(0.012)},
        "style": {k: st[k] for k in ("paper", "ink", "grid", "land", "land_foreign", "border")},
        "font": st.get("font", "serif"), "version": cfg["script_version"],
    }


def main():
    args = parse_args()
    cfg, config_path, out_override = load_config(args)  # chdir to the project root
    out = Path(out_override or cfg.get("web", {}).get("output", "output/web/index.html"))
    out.parent.mkdir(parents=True, exist_ok=True)

    data = build_svg_data(cfg)
    out.write_text(render_page(data), encoding="utf-8")
    rec = provenance.record("make_web.py", cfg, config_path, len(data["terms"]), out)
    provenance.write(rec, out.with_suffix(".provenance.json"))
    print(f"{len(data['terms'])} terms, {len(data['eras'])} eras, {len(data['places'])} places "
          f"-> {out} ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()

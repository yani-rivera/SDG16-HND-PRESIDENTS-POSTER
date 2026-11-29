"""Drawing layers: timeline, era column, basemap, ribbons, birthplace nodes."""
import numpy as np
import matplotlib.patheffects as pe
from geography import bezier
import matplotlib
matplotlib.rcParams["svg.fonttype"] = "none"

def halo(st):
    h = st.get("halo", {"width": 2.5, "color": st["paper"]})
    return [pe.withStroke(linewidth=h["width"], foreground=h["color"])]


def era_colors(eras, palette):
    return {e: palette[i % len(palette)] for i, e in enumerate(eras)}


def timeline(ax, df, lay, st, colors):
    """Ranked rows (seq) with dots placed by year taken office, sized by days."""
    (tx0, tx1), (y0, y1) = lay["timeline_x"], lay["y_range"]
    years = df.took_office.dt.year + df.took_office.dt.dayofyear / 366
    ymin, ymax = np.floor(years.min() / 10) * 10, np.ceil(years.max() / 10) * 10
    ys = np.linspace(y1, y0, len(df))
    xs = tx0 + (years - ymin) / (ymax - ymin) * (tx1 - tx0)
    row_h = (y1 - y0) / max(len(df) - 1, 1)

    for dec in np.arange(ymin, ymax + 1, lay.get("year_step", 50)):
        gx = tx0 + (dec - ymin) / (ymax - ymin) * (tx1 - tx0)
        ax.plot([gx, gx], [y0, y1], color=st["grid"], lw=0.5, zorder=1)
        ax.text(gx, y0 - 0.015, str(int(dec)), ha="center", fontsize=st["fonts"]["axis"], color=st["ink"])
    for y in ys:
        ax.plot([tx0, tx1], [y, y], color=st["grid"], lw=0.3, zorder=1)

    size = np.sqrt(df.days.fillna(1).clip(lower=1)) * 1.6
    ax.scatter(xs, ys, s=size, c=[colors[e] for e in df.era.fillna("Sin era")],
               alpha=0.55, edgecolor="none", zorder=3)
    ax.scatter(xs, ys, s=2, c=st["ink"], zorder=4)

    fs = st["fonts"]["names"]
    for (_, r), y in zip(df.iterrows(), ys):
        label = f"{int(r.seq)}  {r['name']}" if lay["show_names"] else str(int(r.seq))
        ax.text(tx0 - 0.005, y, label, ha="right", va="center", fontsize=fs, color=st["ink"])
    end_x = tx1 + 0.01
    for y in ys:
        ax.plot([end_x], [y], ".", color=st["ink"], ms=1)
    return {i: (end_x, y) for i, y in zip(df.index, ys)}, row_h


def era_column(ax, df, eras, lay, st):
    """Stack one segment per era; each term gets a slot, sorted by destination so strands bundle."""
    (y0, y1), x = lay["y_range"], lay["era_x"]
    gap = 0.012
    unit = ((y1 - y0) - gap * (len(eras) - 1)) / len(df)
    slots, top = {}, y1
    era_col = df.era.fillna("Sin era")
    for era in eras:
        members = df[era_col == era].sort_values(["dest_y", "seq"], ascending=[False, True])
        h = unit * len(members)
        ax.plot([x, x], [top, top - h], color=st["ink"], lw=2.5, solid_capstyle="butt", zorder=5)
        ax.text(x + 0.007, top - h / 2, era.upper(), fontsize=st["fonts"]["era"], va="center",
                color=st["ink"], fontweight="bold", zorder=6,
                bbox=dict(fc=st["paper"], ec="none", alpha=0.7, pad=0.5))
        for i, idx in enumerate(members.index):
            slots[idx] = (x, top - unit * (i + 0.5))
        top -= h + gap
    return slots, unit


def basemap(ax, frame, home, st):
    g = frame.gdf
    g[g.country != home].plot(ax=ax, color=st["land_foreign"], edgecolor=st["border"],
                              lw=0.5, zorder=2)
    g[g.country == home].plot(ax=ax, color=st["land"], edgecolor=st["border"], lw=0.6, zorder=2)


def ribbons(ax, df, starts, slots, colors, unit):
    lw = float(np.clip(unit * 300, 0.6, 4))
    for idx, r in df.iterrows():
        c = colors[r.era if isinstance(r.era, str) else "Sin era"]
        ls = (0, (2, 1.5)) if r.is_defacto else "-"
        ax.plot(*bezier(starts[idx], slots[idx]), color=c, lw=lw, alpha=0.45, ls=ls, zorder=3)
        sx, sy = slots[idx]
        ax.plot(*bezier((sx + 0.003, sy), (r.dest_x, r.dest_y), pull=0.6), color=c, lw=lw,
                alpha=0.4, ls=ls, zorder=4)


def place_nodes(ax, df, lay, st, text):
    """One circle per birthplace, sized by number of terms; labels can be nudged via layout.label_offsets."""
    counts = df.groupby("place_key").agg(n=("seq", "size"), x=("dest_x", "first"),
                                         y=("dest_y", "first"), label=("place_label", "first"))
    offsets = lay.get("label_offsets", {})
    fig_w_in = ax.figure.get_size_inches()[0]
    for _, p in counts.iterrows():
        size = 10 + p.n * 14  # marker area in pt²
        ax.scatter([p.x], [p.y], s=size, facecolor=st["paper"], edgecolor=st["ink"],
                   lw=0.7, zorder=6)
        if p.n >= lay["label_min_terms"]:
            label = p.label
            gap = (size ** 0.5) / 2 / 72 / fig_w_in + 0.002  # start the label just outside the circle
            # label_offsets: {"LABEL": [dx, dy]} or [dx, dy, "right"] to put the label left of the node
            spec = offsets.get(label, [gap, 0.0])
            dx, dy = spec[0], spec[1]
            ha = spec[2] if len(spec) > 2 else "left"
            ax.text(p.x + dx, p.y + dy, label, fontsize=st["fonts"]["places"], ha=ha, va="center",
                    color=st["ink"], zorder=7, path_effects=halo(st))


def titles(ax, text, st):
    ax.text(0.02, 0.965, text["title"], fontsize=st["fonts"]["title"], fontweight="bold", color=st["ink"])
    ax.text(0.02, 0.945, text["subtitle"], fontsize=st["fonts"]["subtitle"], style="italic", color=st["ink"])
    ax.text(0.99, 0.012, text["credits"], ha="right", fontsize=st["fonts"]["credits"], color=st["ink"])


def era_legend(ax, eras, colors, st, x=0.55, y=0.90):
    for i, e in enumerate(eras):
        yy = y - i * 0.016
        ax.plot([x, x + 0.015], [yy, yy], color=colors[e], lw=3, alpha=0.8)
        ax.text(x + 0.02, yy, e, fontsize=st["fonts"]["legend"], va="center", color=st["ink"])

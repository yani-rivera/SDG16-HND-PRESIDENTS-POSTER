"""Where each term's ribbon ends: one node per department (or per town).

node_level "department" (default): many towns are unknown, so every Honduran birth is
drawn at its department. The department comes from the row; if that is empty but the row
has coordinates, it is taken from the polygon the point falls in. Births abroad get one
node per country. Honduran births whose department cannot be found go to the centre of
Honduras (the placeholder point, -86.3, 15.0), labelled "HONDURAS (DEPARTMENT UNKNOWN)".
node_level "town": keep the loader's coordinate + label nodes.
"""
import geopandas as gpd
import pandas as pd

from loader import is_collective
from validate import dept_norm, norm

# geoBoundaries ADM1 names that differ from the Spanish names used in the data/labels
SPANISH = {"bay islands": "Islas de la Bahía"}


def _departments(cfg):
    g = gpd.read_file(cfg["boundaries"][cfg["home_country"]]).to_crs("EPSG:4326")
    g["key"] = g["shapeName"].map(norm)
    g["label"] = g["shapeName"].map(lambda n: SPANISH.get(norm(n), n))
    # Node on the largest part (Islas de la Bahía would otherwise land on Cayos Cochinos);
    # representative_point is always inside the polygon, a centroid may not be.
    proj = g.to_crs(cfg["projected_crs"]).geometry
    largest = proj.apply(lambda geom: max(getattr(geom, "geoms", [geom]), key=lambda p: p.area))
    rp = gpd.GeoSeries(largest, crs=cfg["projected_crs"]).representative_point().to_crs("EPSG:4326")
    g["rlon"], g["rlat"] = rp.x.values, rp.y.values
    return g


def assign(df, cfg):
    if cfg["layout"].get("node_level", "department") != "department":
        return df
    deps = _departments(cfg)
    by_key = deps.set_index("key")
    home = cfg["home_country"].lower()
    is_home = df.country.fillna(cfg["home_country"]).str.strip().str.lower() == home
    is_home &= ~is_collective(df, cfg["layout"].get("collective"))  # they get their own node later

    # department from the point when the row has none
    pts = gpd.GeoDataFrame(df[df.has_xy], geometry=gpd.points_from_xy(df.lon[df.has_xy], df.lat[df.has_xy]),
                           crs="EPSG:4326")
    found = gpd.sjoin(pts, deps[["key", "geometry"]], how="left", predicate="within")
    found = found[~found.index.duplicated()]["key"]
    dept_key = df.department.map(lambda s: dept_norm(s, cfg["home_country"]))
    dept_key = dept_key.where(dept_key != "", found.reindex(df.index))

    df = df.copy()
    df["dept_source"] = pd.NA
    for i in df.index[is_home]:
        k = dept_key.get(i)
        if isinstance(k, str) and k in by_key.index:
            d = by_key.loc[k]
            df.loc[i, ["lon", "lat"]] = d.rlon, d.rlat
            df.loc[i, "has_xy"] = True
            df.loc[i, "place_label"] = d.label.upper()
            df.loc[i, "place_key"] = "dept|" + k
            df.loc[i, "dept_source"] = "row" if dept_norm(df.loc[i, "department"], cfg["home_country"]) else "from point"
        elif isinstance(k, str) and k:
            print(f"Warning: seq {df.loc[i, 'seq']}: department '{df.loc[i, 'department']}' not in the boundaries")
        else:
            # Born in Honduras, department unknown: centre of Honduras (the placeholder point)
            lon, lat = cfg["layout"].get("dept_unknown_lonlat", cfg["unknown_lonlat"][0])
            df.loc[i, ["lon", "lat"]] = lon, lat
            df.loc[i, "has_xy"] = True
            df.loc[i, "place_key"] = "dept|__unknown__"
            df.loc[i, "place_label"] = cfg["text"].get("dept_unknown_label", "HONDURAS (DEPARTMENT UNKNOWN)")
            df.loc[i, "dept_source"] = "unknown"

    abroad = ~is_home & df.has_xy
    for country, rows in df[abroad].groupby(df.country.str.strip()):
        df.loc[rows.index, ["lon", "lat"]] = rows.lon.mean(), rows.lat.mean()
        df.loc[rows.index, "place_label"] = country.upper()
        df.loc[rows.index, "place_key"] = "country|" + norm(country)

    n_pt = int((df.dept_source == "from point").sum())
    n_unk = int((df.dept_source == "unknown").sum())
    if n_pt:
        print(f"{n_pt} term(s) had no department; taken from their coordinates.")
    if n_unk:
        print(f"{n_unk} term(s) born in Honduras with unknown department; drawn at the centre of Honduras.")
    return df

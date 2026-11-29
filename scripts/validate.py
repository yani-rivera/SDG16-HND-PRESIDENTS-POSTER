"""Geocode checks: flag birthplaces whose coordinates cannot be right.

Checks, one row per problem:
- outside_department: point is not inside the department written in the row
- outside_country:    country is Honduras but the point is outside Honduras
- near_placeholder:   point is within `near_deg` of a configured placeholder (geocoder fallback)
- shared_coordinate:  (town nodes only) two or more different place labels share the same coordinate
                      (a geocoder that fell back to a town or department centre)
"""
import unicodedata

import geopandas as gpd
import pandas as pd

ALIASES = {"islas de la bahia": "bay islands"}  # geoBoundaries uses the English name


def norm(s):
    if not isinstance(s, str):
        return ""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()
    return ALIASES.get(s, s)


def dept_norm(s, home):
    """Normalised department; '' when empty or when it just repeats the country (= department unknown)."""
    d = norm(s)
    return "" if d == norm(home) else d


def _department_of(points, cfg):
    adm1 = gpd.read_file(cfg["boundaries"][cfg["home_country"]]).to_crs("EPSG:4326")
    adm1 = adm1.rename(columns={"shapeName": "dept_found"})[["dept_found", "geometry"]]
    joined = gpd.sjoin(points, adm1, how="left", predicate="within")
    return joined[~joined.index.duplicated()]["dept_found"]


def check(df, cfg):
    vcfg = cfg.get("validation", {})
    home = cfg["home_country"]
    rows = df[df.lon.notna() & df.lat.notna()].copy()
    pts = gpd.GeoDataFrame(rows, geometry=gpd.points_from_xy(rows.lon, rows.lat), crs="EPSG:4326")
    rows["dept_found"] = _department_of(pts, cfg)
    issues = []

    def add(r, kind, detail):
        issues.append({"seq": r.seq, "name": r["name"], "birthplace": r.birthplace,
                       "department": r.department, "country": r.country,
                       "lon": r.lon, "lat": r.lat, "issue": kind, "detail": detail})

    is_home = rows.country.fillna(home).str.strip().str.lower() == home.lower()
    for _, r in rows[is_home].iterrows():
        if pd.isna(r.dept_found):
            add(r, "outside_country", f"point is outside {home}")
        elif dept_norm(r.department, home) and dept_norm(r.department, home) != norm(r.dept_found):
            add(r, "outside_department", f"point falls in {r.dept_found}")

    near = vcfg.get("near_placeholder_deg", 0.05)
    for lon, lat in cfg.get("unknown_lonlat", []):
        # The placeholder on a row without department is intentional (department unknown);
        # only flag it when a department is written, or when it is near but not exactly on it.
        exact = ((rows.lon - lon).abs() < 1e-6) & ((rows.lat - lat).abs() < 1e-6)
        no_dept = rows.department.map(lambda s: dept_norm(s, home)) == ""
        sel = ((rows.lon - lon).abs() < near) & ((rows.lat - lat).abs() < near) & ~(exact & no_dept)
        for _, r in rows[sel].iterrows():
            add(r, "near_placeholder", f"within {near}° of placeholder {lon}, {lat}")

    # Only meaningful for town-level nodes; with department nodes, one point per department is by design.
    if cfg["layout"].get("node_level", "department") == "department":
        return pd.DataFrame(issues, columns=["seq", "name", "birthplace", "department", "country",
                                             "lon", "lat", "issue", "detail"])
    rows["coord"] = rows.lon.round(4).astype(str) + "," + rows.lat.round(4).astype(str)
    labels = rows.groupby("coord")["place_label"].nunique()
    for coord in labels[labels > 1].index:
        names = sorted(rows.loc[rows.coord == coord, "place_label"].unique())
        for _, r in rows[rows.coord == coord].iterrows():
            add(r, "shared_coordinate", "same point as: " + "; ".join(n for n in names if n != r.place_label))

    return pd.DataFrame(issues, columns=["seq", "name", "birthplace", "department", "country",
                                         "lon", "lat", "issue", "detail"])


def report(issues, path):
    issues.to_csv(path, index=False, encoding="utf-8-sig")
    if issues.empty:
        print("Geocode check: no problems found.")
        return
    print(f"Geocode check: {len(issues)} problem(s), see {path}")
    print(issues.groupby("issue").size().to_string())

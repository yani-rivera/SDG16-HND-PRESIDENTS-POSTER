"""Basemap loading and placement on the page, plus ribbon curves."""
import numpy as np
import pandas as pd
import geopandas as gpd


class MapFrame:
    """Projects lon/lat into page units (0-1) inside a box, keeping true shape."""

    def __init__(self, countries, cfg, fig_wh):
        layers = []
        for country in countries:
            g = gpd.read_file(cfg["boundaries"][country]).to_crs(cfg["projected_crs"])
            g["country"] = country
            layers.append(g[["country", "geometry"]])
        self.crs = cfg["projected_crs"]
        self.gdf = gpd.GeoDataFrame(pd.concat(layers, ignore_index=True), crs=self.crs)

        minx, miny, maxx, maxy = self.gdf.total_bounds
        x0, y0, x1, y1 = cfg["layout"]["map_box"]
        W, H = fig_wh
        s = min((x1 - x0) * W / (maxx - minx), (y1 - y0) * H / (maxy - miny))
        sx, sy = s / W, s / H
        ox = x0 + ((x1 - x0) - (maxx - minx) * sx) / 2
        oy = y0 + ((y1 - y0) - (maxy - miny) * sy) / 2
        self.affine = [sx, 0, 0, sy, ox - minx * sx, oy - miny * sy]
        self.gdf["geometry"] = self.gdf.geometry.affine_transform(self.affine)

    def project(self, lon, lat):
        pts = gpd.GeoSeries(gpd.points_from_xy(lon, lat), crs="EPSG:4326").to_crs(self.crs)
        pts = pts.affine_transform(self.affine)
        return np.column_stack([pts.x, pts.y])


def countries_needed(df, cfg):
    found = set(df.loc[df.has_xy, "country"])
    order = [cfg["home_country"]] + [c for c in cfg["boundaries"] if c != cfg["home_country"]]
    offmap = {k.lower() for k in cfg["layout"].get("offmap", {})}
    missing = {c for c in found - set(cfg["boundaries"]) if c.lower() not in offmap}
    if missing:
        print(f"Warning: no boundary file for {sorted(missing)}; their points are drawn without an outline.")
    return [c for c in order if c in found or c == cfg["home_country"]]


def bezier(p0, p1, n=60, pull=0.5):
    """Horizontal S-curve from p0 to p1."""
    (x0, y0), (x1, y1) = p0, p1
    dx = (x1 - x0) * pull
    t = np.linspace(0, 1, n)[:, None]
    c = np.array([[x0, y0], [x0 + dx, y0], [x1 - dx, y1], [x1, y1]])
    b = ((1 - t) ** 3 * c[0] + 3 * (1 - t) ** 2 * t * c[1]
         + 3 * (1 - t) * t ** 2 * c[2] + t ** 3 * c[3])
    return b[:, 0], b[:, 1]

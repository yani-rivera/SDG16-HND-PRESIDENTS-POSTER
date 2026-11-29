"""Read the presidents table and normalise it to the columns the plot needs."""
from pathlib import Path

import pandas as pd

UNKNOWN_KEY = "__unknown__"        # rows without lon/lat
COLLECTIVE_KEY = "__collective__"  # councils, juntas, provisional governments


def _read(path, sheet):
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        return pd.read_excel(path, sheet_name=sheet)
    for enc in ("utf-8-sig", "mac_roman", "latin-1"):
        try:
            return pd.read_csv(path, encoding=enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Could not decode {path}")


def fix_mojibake(text):
    """Repair UTF-8 text that was decoded as Mac Roman or Latin-1 (e.g. 'Jos√©' -> 'José')."""
    if not isinstance(text, str):
        return text
    for enc in ("mac_roman", "latin-1"):
        try:
            fixed = text.encode(enc).decode("utf-8")
            if fixed != text:
                return fixed
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return text


def _resolve(df, prefix):
    """Find a column by exact name, else by case-insensitive prefix (headers are often truncated)."""
    if prefix in df.columns:
        return prefix
    hits = [c for c in df.columns if str(c).strip().lower().startswith(prefix.lower())]
    if not hits:
        raise KeyError(f"No column starts with '{prefix}'. Columns: {list(df.columns)}")
    return hits[0]


def load_terms(cfg):
    raw = _read(cfg["input"], cfg.get("sheet", 0))
    raw.columns = [fix_mojibake(str(c)).strip() for c in raw.columns]
    cols = {k: _resolve(raw, v) for k, v in cfg["columns"].items()}
    df = raw[list(cols.values())].copy()
    df.columns = list(cols.keys())

    for c in ("name", "era", "status", "party", "birthplace", "department", "country"):
        df[c] = df[c].map(fix_mojibake).astype("string").str.strip()

    for c in ("took_office", "left_office"):
        df[c] = pd.to_datetime(df[c], dayfirst=cfg.get("date_dayfirst", True), errors="coerce")
    df["days"] = pd.to_numeric(df["days"], errors="coerce")
    missing = df["days"].isna()
    df.loc[missing, "days"] = (df.left_office - df.took_office).dt.days[missing]
    for c in ("lon", "lat", "seq"):
        df[c] = pd.to_numeric(df[c], errors="coerce")

    df["country"] = df["country"].fillna(cfg["home_country"])
    df["is_defacto"] = df["status"].fillna("").str.lower().apply(
        lambda s: any(k in s for k in cfg["style"]["defacto_keywords"]))
    df["has_xy"] = df.lon.notna() & df.lat.notna() & ~is_placeholder(df, cfg)
    df["era"] = df["era"].fillna(cfg["text"].get("no_era_label", "No era"))
    unknown_label = cfg["text"].get("unknown_label", "UNKNOWN BIRTHPLACE")
    df["place_label"] = df.apply(lambda r: place_label(r, unknown_label), axis=1)
    df["place_key"] = place_keys(df)
    return df.sort_values("seq").reset_index(drop=True)


def is_placeholder(df, cfg):
    """Rows whose lon/lat equal a configured 'unknown' placeholder (e.g. the Honduras centroid)."""
    tol = cfg.get("unknown_lonlat_tol_deg", 1e-6)
    hit = pd.Series(False, index=df.index)
    for lon, lat in cfg.get("unknown_lonlat", []):
        hit |= ((df.lon - lon).abs() < tol) & ((df.lat - lat).abs() < tol)
    return hit


def place_label(r, unknown_label):
    """Town name; '(DEPT)' when only the department is known; unknown_label when nothing is."""
    if not r.has_xy:
        return unknown_label
    if pd.notna(r.birthplace) and r.birthplace:
        return r.birthplace.upper()
    if pd.notna(r.department) and r.department:
        return f"({r.department.upper()})"
    return "?"


def place_keys(df):
    """One node per distinct coordinate + label, so different places never merge into one node."""
    key = (df.lon.round(4).astype(str) + "," + df.lat.round(4).astype(str)
           + " | " + df.place_label)
    return key.where(df.has_xy, UNKNOWN_KEY)


def is_collective(df, spec):
    names = df["name"].fillna("").str.lower()
    if not spec:
        return pd.Series(False, index=df.index)
    return names.apply(lambda n: any(k in n for k in spec["keywords"]))


def mark_collective(df, spec):
    """Councils, juntas and provisional governments have no single birthplace: give them their own node."""
    if not spec:
        return df
    sel = is_collective(df, spec)
    df.loc[sel, "place_key"] = COLLECTIVE_KEY
    df.loc[sel, "place_label"] = spec.get("label", "COLLECTIVE GOVERNMENT")
    df.loc[sel, "dest_x"], df.loc[sel, "dest_y"] = spec["xy"]
    return df


def era_order(df):
    """Eras in the order they first appear."""
    return list(dict.fromkeys(df.era))

"""Download hourly NO2 + PM2.5 for every site in data/sites.csv.

London sites  -> London Air Quality Network (LAQN) API, Imperial College London
                 (+ DEFRA UK-AIR to fill gaps, for the sites that are in both networks)
Control sites -> DEFRA UK-AIR (AURN network) via the openair RData files

Downloads are cached in data/raw/ (gitignored), so re-running only downloads
what's missing. Outputs:
    data/raw_tables/<sensor>.csv   every reading as downloaded, before cleaning
                                   (src/clean.py takes it from here)

    python src/fetch_data.py
"""
from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import pyreadr
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = Path(os.environ.get("ULEZ_RAW_DIR", ROOT / "data" / "raw"))  # download cache
RAW_TABLES = ROOT / "data" / "raw_tables"  # the raw readings as one CSV per sensor
RAW_COLS = ["source", "site_code", "pollutant", "datetime", "value"]
START_YEAR, END_YEAR = 2016, 2026

LAQN_URL = ("https://api.erg.ic.ac.uk/AirQuality/Data/SiteSpecies/"
            "SiteCode={site}/SpeciesCode={sp}/StartDate={y}-01-01/EndDate={y1}-01-01/Json")
DEFRA_URL = "https://uk-air.defra.gov.uk/openair/R_data/{site}_{y}.RData"


def _get(url: str, dest: Path) -> Path | None:
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=120)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            dest.write_bytes(r.content)
            return dest
        except requests.RequestException:
            time.sleep(2 ** attempt)
    print(f"  !! gave up on {url}")
    return None


def fetch_laqn(site: str, sp: str, year: int) -> pd.DataFrame:
    """One sensor-pollutant-year from London Air, exactly as downloaded (values still text)."""
    dest = RAW / "laqn" / f"{site}_{sp}_{year}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not _get(LAQN_URL.format(site=site, sp=sp, y=year, y1=year + 1), dest):
        return pd.DataFrame()
    rows = json.loads(dest.read_text()).get("RawAQData", {}).get("Data", [])
    if isinstance(rows, dict):
        rows = [rows]
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.rename(columns={"@MeasurementDateGMT": "datetime", "@Value": "value"})
    return df.assign(source="LAQN", site_code=site, pollutant="PM2.5" if sp == "PM25" else "NO2")


def fetch_defra(site: str, year: int, as_code: str | None = None) -> pd.DataFrame:
    """One sensor-year from DEFRA. The file has a column per pollutant, so it's
    melted to the same long shape as London Air (one row per hour per pollutant)."""
    dest = RAW / "defra" / f"{site}_{year}.RData"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not _get(DEFRA_URL.format(site=site, y=year), dest):
        return pd.DataFrame()
    df = next(iter(pyreadr.read_r(str(dest)).values()))
    cols = [c for c in ("NO2", "PM2.5") if c in df.columns]
    df = df.melt(id_vars="date", value_vars=cols, var_name="pollutant", value_name="value")
    # both sources stamp the start of the hour in GMT (checked: r = 0.98 on overlap)
    df["datetime"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.strftime("%Y-%m-%d %H:%M:%S")
    return df.drop(columns="date").assign(source="DEFRA", site_code=as_code or site)


def save_raw_tables(raw: pd.DataFrame) -> None:
    """One CSV per sensor with every reading as downloaded, before any cleaning."""
    RAW_TABLES.mkdir(parents=True, exist_ok=True)
    for site, g in raw.groupby("site_code"):
        g[RAW_COLS].sort_values(["pollutant", "datetime", "source"]) \
            .to_csv(RAW_TABLES / f"{site}.csv", index=False)
    print(f"Saved raw tables for {raw.site_code.nunique()} sensors -> {RAW_TABLES}")


def main() -> None:
    sites = pd.read_csv(ROOT / "data" / "sites.csv")
    years = range(START_YEAR, END_YEAR + 1)
    jobs = []
    for s in sites.itertuples():
        for y in years:
            if s.source == "LAQN":
                for sp in s.pollutants.split(";"):
                    jobs.append((fetch_laqn, (s.site_code, sp, y)))
            if isinstance(s.defra_code, str):  # control sites, plus London backfill
                jobs.append((fetch_defra, (s.defra_code, y, s.site_code)))
    print(f"Fetching {len(jobs)} site-years (cached ones are instant)...")
    with ThreadPoolExecutor(max_workers=4) as pool:  # be nice to the APIs
        frames = list(pool.map(lambda j: j[0](*j[1]), jobs))

    raw = pd.concat([f for f in frames if not f.empty], ignore_index=True)
    save_raw_tables(raw)


if __name__ == "__main__":
    main()

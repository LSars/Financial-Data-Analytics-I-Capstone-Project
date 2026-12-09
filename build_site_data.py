"""Build the website's data file, data/counties.csv, from the master workbook county_table.xlsx.

One row per scored county (3,143: all U.S. counties and county equivalents, Connecticut as its 8 historical
counties; Puerto Rico's municipios are left out because most sources do not cover them). Only the columns the
website scores or shows are kept. data/meta.json holds counts the methodology page quotes.

Run from the capstone folder:  python prep/build_site_data.py
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / "county_table.xlsx"
DATA = ROOT / "data"


def sheet(name, key="fips"):
    d = pd.read_excel(BOOK, sheet_name=name, dtype={"GEOID": str, "fips": str, "rpp_area": str, "cbsa_code": str})
    d = d[d[key].notna() & d[key].astype(str).str.fullmatch(r"\d{5}")]
    st = "USPS" if "USPS" in d else "state"
    return d[d[st] != "PR"].reset_index(drop=True)


spine = sheet("county_table", key="GEOID").rename(columns={"GEOID": "fips", "NAME": "county", "USPS": "state"})
rent = sheet("rent")
emp = sheet("employment")
crime = sheet("crime")
col = sheet("cost_of_living")
pts = pd.read_csv(DATA / "geo_county_points.csv", dtype={"fips": str})

d = spine[["fips", "county", "state", "POPESTIMATE2024"]].rename(columns={"POPESTIMATE2024": "population_2024"})
d = d.merge(rent[["fips", "rent_final", "rent_source"]], on="fips", how="left", validate="one_to_one")
d = d.merge(crime[["fips", "violent_rate_final", "property_rate_final", "rate_source", "coverage_pct"]],
            on="fips", how="left", validate="one_to_one")
d = d.merge(col[["fips", "col_index", "rpp_level"]], on="fips", how="left", validate="one_to_one")
d = d.merge(emp[["fips", "unemp_rate_2023_final", "total_avg_annual_pay_2025_final", "labor_force_pct_chg_2018_23_final",
                 "total_emp_pct_chg_2024_25_final", "rucc_2023_final", "employment_source"]],
            on="fips", how="left", validate="one_to_one")
d = d.merge(pts[["fips", "lat", "lon"]], on="fips", how="left", validate="one_to_one")
d = d.rename(columns={
    "rent_final": "rent", "violent_rate_final": "violent_rate", "property_rate_final": "property_rate",
    "rate_source": "crime_source", "coverage_pct": "crime_coverage_pct", "col_index": "col_index",
    "unemp_rate_2023_final": "unemployment_rate", "total_avg_annual_pay_2025_final": "avg_pay",
    "labor_force_pct_chg_2018_23_final": "labor_force_change", "total_emp_pct_chg_2024_25_final": "job_change",
    "rucc_2023_final": "rucc"})
d["rucc"] = d.rucc.astype("Int64")
d["label"] = d.county + ", " + d.state

USED = ["rent", "violent_rate", "property_rate", "col_index", "unemployment_rate", "avg_pay", "labor_force_change",
        "job_change", "rucc", "lat", "lon"]
miss = d[USED].isna().sum()
print(f"counties {len(d)}, unique fips {d.fips.is_unique}, unique labels {d.label.is_unique}")
print("missing in used columns:", miss[miss > 0].to_dict() or "none")
assert miss.sum() == 0 and d.fips.is_unique
d.to_csv(DATA / "counties.csv", index=False, encoding="utf-8")

meta = {
    "counties": len(d),
    "puerto_rico_left_out": 78,
    "rent_zillow": int((d.rent_source == "Zillow ZORI").sum()),
    "rent_estimated": int(d.rent_source.str.startswith("Estimate").sum()),
    "crime_measured": int((d.crime_source == "FBI Return A 2025").sum()),
    "crime_estimated": int(d.crime_source.str.startswith("Estimate").sum()),
    "crime_low_coverage": int((d.crime_coverage_pct < 50).sum()),
    "employment_estimated": int(d.employment_source.str.startswith("Partly").sum()),
    "col_state_rpp": int((d.rpp_level == "state").sum()),
}
# Leave-one-out accuracy tests of the surrounding-county estimates (written by the FDA1housing build scripts).
for name in ("estimate_tests_rent.json", "estimate_tests_crime.json"):
    meta.update(json.loads((ROOT.parent / "FDA1housing" / "data_clean" / name).read_text(encoding="utf-8")))
(DATA / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
print("meta:", meta)

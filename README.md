# County Fit Finder

A Streamlit website that helps a finance graduate decide where to live. Visitors take a short quiz; their answers
become weights; every U.S. county (3,143, Puerto Rico excluded) gets a 0-100 fit score and is ranked. Visitors can
compare two counties side by side, see charts, and read how the score is built ("How this works" tab).

## Run it

```
pip install -r requirements.txt
streamlit run app.py
```

## Files

| Path | What it is |
|---|---|
| `app.py` | The website: quiz, ranking, comparison, charts, methodology |
| `lib/scoring.py` | Weights, factor scores and the fit score |
| `lib/proximity.py` | Hometown / ZIP lookup, distance to every county, home map |
| `data/counties.csv` | One row per scored county with every factor the site uses |
| `data/meta.json` | Counts quoted on the methodology page |
| `data/geo_*.csv` | Census Gazetteer points for places, ZIP areas and counties |
| `county_table.xlsx` | Master workbook: one sheet per factor (rent, employment, crime, cost of living) |
| `prep/build_site_data.py` | Rebuilds `data/counties.csv` and `data/meta.json` from the workbook |

## Factors

Rent (Zillow ZORI, Oct 2026), crime (FBI Return A, 2025), cost of living (EPI Family Budget Calculator 2026 +
BEA Regional Price Parities 2024, C2ER weights), unemployment and labor-force growth (USDA ERS / BLS LAUS, 2023),
average pay and job change (BLS QCEW, 2025), setting (USDA Rural-Urban Continuum Codes 2023) and distance from
home (Census 2025 Gazetteer). Sources, dates, directions and caveats are on the site's "How this works" tab.

# Hattira yaava aspatre? (ಹತ್ತಿರ ಯಾವ ಆಸ್ಪತ್ರೆ?)

Live at https://hattira-aspatre.github.io/hattira/

Nearest government hospital in Karnataka.

Shows the nearest government facility at each level of care: PHC, CHC, taluk hospital, district hospital, medical college hospital. English and Kannada.

Run locally: `python3 -m http.server -d docs`, then open http://localhost:8000. Double-clicking `index.html` does not work, because browsers block it from loading the data files. To host, upload `docs/` to any static host over https ("Use my location" needs https).

## Data

Last field of each row in `docs/facilities.json` is its source:
- `NIN`: national registry of health facilities (Ministry of Health and Family Welfare), Government Open Data License – India. Copy used: bharatlas `nin_health_facilities` parquet, data.bharatlas.com.
- `OSM`: OpenStreetMap, ODbL. Credit it, and share changes to the combined data under ODbL.
- `OVT`: Overture Maps places, CDLA-Permissive 2.0, release 2026-12-16.0.
- `KSRSAC`: Bengaluru Namma Clinics (launched Feb 2023) and referral hospitals, downloaded from OpenCity, which labels them "Other (Public Domain)" and names KSRSAC as source. KSRSAC's own confirmation has not been seen. To remove them, delete `data/opencity/`, rebuild, and take the credit out of the page footer.

District, medical college and specialist hospitals, and taluk or urban centres missing from the registry, are reviewed lists inside `tools/build_data.py`.

Rebuild:
1. `python3 tools/fetch_overture.py release/2026-12-16.0/ overture.json` (Overture removes old releases; use the newest)
2. `python3 tools/build_data.py data/nin.parquet data/overture.json docs` (needs pyarrow)

The input files are not in this repository (see Raw data).

Known gaps: about 360 PHC-level centres that the state's own map shows are absent; Arasikere Taluk Hospital; the registry's survey date is not published.

Test: `node tools/check.js <folder for screenshots>`

## Raw data

`data/` is not in the public repository: the registry file contains phone numbers, which the site does not use.

## Reports

"Report a mistake" opens a Tally form; its address is `REPORT` in `docs/index.html`. Check a report before changing the data.

# US zip code and county reference

Public U.S. Census Bureau data, reshaped for Power BI. Read anonymously by the Utility dataflow of every club on
the CDS standard model (Member Locations and Distance pages), and by anything else that needs zip-to-county or
zip-to-point lookups.

| File | Rows | What |
|---|---|---|
| `us-zip-codes.csv` | 33,791 | One row per 2020 ZCTA (Census zip code area): internal point latitude/longitude, assigned 2020 county, state |
| `us-counties.csv` | 3,232 | One row per 2020 county: internal point, land area, state |
| `us-counties-2020-5m.geojson` | 3,234 | County boundaries (Census cartographic boundary file, 1:5,000,000) |
| `us-counties-2020-5m.topojson` | 3,234 | The same boundaries as TopoJSON (object `counties`) |
| `us-counties-2020-5m-map.geojson` | 3,234 | The same boundaries with `fillOpacity` 0.95 on every feature, for the Azure Map reference layer (it draws data-bound shapes at 50% unless the file says otherwise) |

| `zip-areas/<ST>.geojson` | 33,791 | Zip code area (ZCTA) boundaries split by state (`StateAbbr` of `us-zip-codes.csv`), simplified (~80 m) for map layers; each feature carries `Zip` and `fillOpacity` 0.9 |

`us-zip-codes.csv` columns: `Zip, Latitude, Longitude, CountyFIPS, County, StateFIPS, StateAbbr, State, CountyState,
CountyLandShare, LandSqMi`. `CountyState` (e.g. `Westchester County, NY`) is the key shared by all four files. Keep
`Zip` as text (leading zeros).

Raw files: `https://raw.githubusercontent.com/Club-Data-Services/reference-data/main/<file>`

## Sources (www2.census.gov)
- 2025 Gazetteer, ZCTAs (`2025_Gaz_zcta_national.txt`): ZCTA internal points. ZCTAs are fixed for the 2020 decade.
- 2020 ZCTA-to-county relationship file (`tab20_zcta520_county20_natl.txt`).
- 2020 Gazetteer, counties (`2020_Gaz_counties_national.txt`).
- 2020 cartographic boundary counties (`cb_2020_us_county_5m`).
- 2020 cartographic boundary ZCTAs (`cb_2020_us_zcta520_500k`).

2020 county geography is used throughout so Connecticut keeps its eight counties (Census files from 2022 on use
Connecticut planning regions).

## Notes
- A ZCTA that crosses county lines is assigned to the county with the largest part of its land area;
  `CountyLandShare` is that share (1.000 = entirely in one county).
- ZCTAs cover residential delivery areas. PO-box-only and single-building zip codes (e.g. 10041) have no ZCTA and
  are not in the table.
- Distances from a zip are to its internal point, not to a street address.

## Rebuilding
1. Download the files above into an empty folder (unzip each archive into its own folder).
2. `python -I scripts/build_zip_reference.py <download dir> <out dir>` writes the two CSVs.
3. `python -I scripts/build_county_shapes.py <dir>/cb_2020_us_county_5m us-counties-2020-5m.geojson --digits 4`, and
   the same with `--format topojson`, write the boundary files.
4. `python -I scripts/build_county_shapes.py <dir>/cb_2020_us_zcta520_500k us-zip-areas.geojson --kind zcta --tolerance 0.0008
   --digits 4 --fill-opacity 0.9`, then split its features by the zip's `StateAbbr` into `zip-areas/<ST>.geojson`.

Census data is in the public domain.

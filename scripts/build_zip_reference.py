"""Build the shared US zip (ZCTA) and county reference files from public Census data.

Outputs (into OUT_DIR):
  us-zip-codes.csv     one row per 2020 ZCTA: point, assigned 2020 county, state
  us-counties.csv      one row per 2020 county: internal point, land area, state

Inputs (downloaded by the caller into SRC_DIR, see zip-codes.md):
  2025_Gaz_zcta_national.txt          Census Gazetteer, ZCTA internal points (ZCTAs are fixed for the 2020 decade)
  tab20_zcta520_county20_natl.txt     Census 2020 ZCTA-to-county relationship file
  2020_Gaz_counties_national.txt      Census Gazetteer, 2020 counties (keeps Connecticut's 8 counties;
                                      2022+ Census files use CT planning regions instead)

A ZCTA that crosses county lines is assigned to the county holding the largest part of its land area
(water area if it has no land); CountyLandShare is that county's share.

Usage: python -I build_zip_reference.py SRC_DIR OUT_DIR
"""
import csv
import sys
from pathlib import Path

STATES = {  # FIPS: (abbr, name)
    "01": ("AL", "Alabama"), "02": ("AK", "Alaska"), "04": ("AZ", "Arizona"), "05": ("AR", "Arkansas"),
    "06": ("CA", "California"), "08": ("CO", "Colorado"), "09": ("CT", "Connecticut"), "10": ("DE", "Delaware"),
    "11": ("DC", "District of Columbia"), "12": ("FL", "Florida"), "13": ("GA", "Georgia"), "15": ("HI", "Hawaii"),
    "16": ("ID", "Idaho"), "17": ("IL", "Illinois"), "18": ("IN", "Indiana"), "19": ("IA", "Iowa"),
    "20": ("KS", "Kansas"), "21": ("KY", "Kentucky"), "22": ("LA", "Louisiana"), "23": ("ME", "Maine"),
    "24": ("MD", "Maryland"), "25": ("MA", "Massachusetts"), "26": ("MI", "Michigan"), "27": ("MN", "Minnesota"),
    "28": ("MS", "Mississippi"), "29": ("MO", "Missouri"), "30": ("MT", "Montana"), "31": ("NE", "Nebraska"),
    "32": ("NV", "Nevada"), "33": ("NH", "New Hampshire"), "34": ("NJ", "New Jersey"), "35": ("NM", "New Mexico"),
    "36": ("NY", "New York"), "37": ("NC", "North Carolina"), "38": ("ND", "North Dakota"), "39": ("OH", "Ohio"),
    "40": ("OK", "Oklahoma"), "41": ("OR", "Oregon"), "42": ("PA", "Pennsylvania"), "44": ("RI", "Rhode Island"),
    "45": ("SC", "South Carolina"), "46": ("SD", "South Dakota"), "47": ("TN", "Tennessee"), "48": ("TX", "Texas"),
    "49": ("UT", "Utah"), "50": ("VT", "Vermont"), "51": ("VA", "Virginia"), "53": ("WA", "Washington"),
    "54": ("WV", "West Virginia"), "55": ("WI", "Wisconsin"), "56": ("WY", "Wyoming"), "60": ("AS", "American Samoa"),
    "66": ("GU", "Guam"), "69": ("MP", "Northern Mariana Islands"), "72": ("PR", "Puerto Rico"),
    "78": ("VI", "U.S. Virgin Islands"),
}


def read_tab(path, sep):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=sep))
    head = [h.strip() for h in rows[0]]
    return [dict(zip(head, [v.strip() for v in r])) for r in rows[1:] if r]


def main(src, out):
    src, out = Path(src), Path(out)
    out.mkdir(parents=True, exist_ok=True)

    counties = {}
    for r in read_tab(src / "2020_Gaz_counties_national.txt", "\t"):
        st = STATES[r["GEOID"][:2]]
        counties[r["GEOID"]] = {
            "CountyFIPS": r["GEOID"], "County": r["NAME"], "StateFIPS": r["GEOID"][:2], "StateAbbr": st[0],
            "State": st[1], "CountyState": f'{r["NAME"]}, {st[0]}',
            "Latitude": r["INTPTLAT"], "Longitude": r["INTPTLONG"], "LandSqMi": r["ALAND_SQMI"],
        }

    # best county per ZCTA by land area (water as tie-break for all-water parts)
    best = {}
    for r in read_tab(src / "tab20_zcta520_county20_natl.txt", "|"):
        z = r["GEOID_ZCTA5_20"]
        if not z:
            continue  # county area outside any ZCTA
        land, water = int(r["AREALAND_PART"] or 0), int(r["AREAWATER_PART"] or 0)
        zland = int(r["AREALAND_ZCTA5_20"] or 0)
        key = (land, water)
        if z not in best or key > best[z][0]:
            best[z] = (key, r["GEOID_COUNTY_20"], land / zland if zland else 1.0)
        fips = r["GEOID_COUNTY_20"]
        if fips not in counties:  # territories missing from the county Gazetteer (e.g. U.S. Virgin Islands)
            st = STATES[fips[:2]]
            counties[fips] = {
                "CountyFIPS": fips, "County": r["NAMELSAD_COUNTY_20"], "StateFIPS": fips[:2], "StateAbbr": st[0],
                "State": st[1], "CountyState": f'{r["NAMELSAD_COUNTY_20"]}, {st[0]}',
                "Latitude": "", "Longitude": "", "LandSqMi": f'{int(r["AREALAND_COUNTY_20"] or 0) / 2589988.11:.3f}',
            }

    zips = []
    for r in read_tab(src / "2025_Gaz_zcta_national.txt", "|"):  # 2025 Gazetteer is pipe-delimited
        z = r["GEOID"]
        if z not in best:
            raise SystemExit(f"ZCTA {z} has no county in the relationship file")
        _, fips, share = best[z]
        c = counties[fips]
        zips.append({
            "Zip": z, "Latitude": r["INTPTLAT"], "Longitude": r["INTPTLONG"], "CountyFIPS": fips,
            "County": c["County"], "StateFIPS": c["StateFIPS"], "StateAbbr": c["StateAbbr"], "State": c["State"],
            "CountyState": c["CountyState"], "CountyLandShare": f"{share:.3f}", "LandSqMi": r["ALAND_SQMI"],
        })
    zips.sort(key=lambda x: x["Zip"])

    def write(name, rows):
        with open(out / name, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        print(f"{name}: {len(rows)} rows")

    write("us-zip-codes.csv", zips)
    write("us-counties.csv", sorted(counties.values(), key=lambda x: x["CountyFIPS"]))


if __name__ == "__main__":
    main(*sys.argv[1:3])

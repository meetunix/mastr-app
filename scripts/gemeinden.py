"""Converts the Gemeindeverzeichnis of Destatis into the place list of the maps
page (assets/gemeinden.csv).

The Gemeindeverzeichnis lists all Gemeinden of Germany with their Kreis, Land,
area, population and the coordinates of their geographic center. It is
published quarterly as an Excel file ("Gemeindeverzeichnis-Informationssystem
GV-ISys", "Alle politisch selbständigen Gemeinden mit ausgewählten Merkmalen"):

https://www.destatis.de/DE/Themen/Laender-Regionen/Regionales/Gemeindeverzeichnis/Administrativ/Archiv/GVAuszugQ/AuszugGV3QAktuell.html

Update the place list (the Gebietsstand on the Impressum page follows the file):

    uv run --with openpyxl python scripts/gemeinden.py AuszugGV3QAktuell.xlsx

The entries without coordinates (e.g. coastal waters) are left out, they
can't be shown on the map.
"""

import argparse
import os
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "assets" / "gemeinden.csv"
SHEET_PREFIX = "Onlineprodukt_Gemeinden"

# The maps page selects the state of a Gemeinde by the name of its Land, so the
# Länder have to be named like its states. (strings.py needs the URL variables
# of the app, which are not used here.)
os.environ.setdefault("MASTR_STATIC_URL", "unused")
os.environ.setdefault("MASTR_STATIC_PUBLIC_URL", "unused")
sys.path.insert(0, str(ROOT))
from mastr_webapp.strings import static_table_states  # noqa: E402

# columns of the sheet (the header spans several rows, so they are taken by position)
SATZART, TEXTKENNZEICHEN = 0, 1
LAND, RB, KREIS, VB, GEM = 2, 3, 4, 5, 6  # parts of the Regionalschlüssel
NAME, FLAECHE, EINWOHNER, LON, LAT = 7, 8, 9, 14, 15
EXPECTED_HEADER = {SATZART: "Satzart", NAME: "Gemeindename", LON: "Längengrad", LAT: "Breitengrad"}

# Satzart: kind of the row
SATZ_LAND, SATZ_KREIS, SATZ_VERBAND, SATZ_GEMEINDE = "10", "40", "50", "60"
# Textkennzeichen of Kreise, Gemeindeverbände and Gemeinden
TK_KREISFREI = {"41", "42"}  # kreisfreie Stadt, Stadtkreis
TK_KREIS, TK_LANDKREIS = "43", "44"
TK_VERBAND = {"51": "Amt", "52": "Samtgemeinde", "53": "Verbandsgemeinde", "54": "Verwaltungsgemeinschaft"}
TK_GEMEINDEFREI = {"65", "66"}  # gemeindefreies Gebiet, bewohnt / unbewohnt

# bounding box of Germany, to check the coordinates
GERMANY_LAT, GERMANY_LON = (47.2, 55.1), (5.8, 15.1)


def short_name(name: str) -> str:
    """The name without the title after the comma: "Kiel, Landeshauptstadt"
    -> "Kiel", "Rostock, Hanse- und Universitätsstadt" -> "Rostock"."""
    return name.split(",", 1)[0].strip()


def title(name: str) -> str:
    """The title after the comma: "Garding, Kirchspiel" -> "Kirchspiel"."""
    return name.split(",", 1)[1].strip() if "," in name else ""


def kreis_name(textkennzeichen: str, name: str) -> str:
    """The Kreis as shown with its Gemeinden: "Landkreis Gifhorn", "Kreis
    Dithmarschen", "Hochsauerlandkreis". Empty for kreisfreie Städte, which
    are their own Kreis."""
    if textkennzeichen in TK_KREISFREI:
        return ""
    name = short_name(name)
    if "kreis" in name.lower() or "region" in name.lower():
        return name
    if textkennzeichen == TK_LANDKREIS:
        return f"Landkreis {name}"
    if textkennzeichen == TK_KREIS:
        return f"Kreis {name}"
    return name


def verband_name(textkennzeichen: str, name: str) -> str:
    """The Gemeindeverband: "Amt Anklam-Land", "Samtgemeinde Harsefeld".
    Empty for other kinds, e.g. a verbandsfreie Gemeinde, which is its own
    Gemeindeverband."""
    kind = TK_VERBAND.get(textkennzeichen)
    if not kind:
        return ""
    name = short_name(name)
    return name if name.startswith(kind) else f"{kind} {name}"


def check_header(rows: pd.DataFrame) -> None:
    """Fails if the layout of the sheet differs from the one this script knows."""
    for column, expected in EXPECTED_HEADER.items():
        if not rows[column].head(10).eq(expected).any():
            sys.exit(f"Unexpected sheet layout: no column '{expected}' at position {column}")


def gebietsstand(rows: pd.DataFrame) -> str:
    """Date of the territorial status, from the title in the first row."""
    match = re.search(r"am (\d{2}\.\d{2}\.\d{4})", str(rows.iloc[0, 0]))
    if not match:
        sys.exit(f"No Gebietsstand in the title: {rows.iloc[0, 0]!r}")
    return match.group(1)


def german_float(value: str) -> float:
    """The coordinates are text with a decimal comma, the other numbers are
    numbers; missing values become NaN."""
    return float(str(value).replace(",", ".")) if pd.notna(value) else float("nan")


def has_coordinates(gemeinden: pd.DataFrame) -> pd.Series:
    """Some entries have no coordinates, or 0/0 (e.g. the deutsch-luxemburgisches
    Hoheitsgebiet); they can't be shown on the map."""
    lat = gemeinden[LAT].fillna("0").map(german_float)
    lon = gemeinden[LON].fillna("0").map(german_float)
    return (lat != 0) & (lon != 0)


def key(rows: pd.DataFrame, parts: list[int]) -> pd.Series:
    """The given parts of the Regionalschlüssel, joined."""
    result = rows[parts[0]]
    for part in parts[1:]:
        result = result + rows[part]
    return result


def names_by_key(rows: pd.DataFrame, satzart: str, parts: list[int], name) -> dict[str, str]:
    """The names of the rows of a Satzart (name: function of Textkennzeichen
    and name), by the given parts of the Regionalschlüssel."""
    rows = rows[rows[SATZART] == satzart]
    return dict(zip(key(rows, parts), map(name, rows[TEXTKENNZEICHEN], rows[NAME])))


def distinguish(places: pd.DataFrame) -> pd.Series:
    """What tells Gemeinden of the same name in the same Kreis apart (empty for
    all others): their Gemeindeverband ("Amt Anklam-Land", "Amt Landhagen"),
    in the same Gemeindeverband the title of their name ("Stadt", "Kirchspiel")."""
    zusatz = pd.Series("", index=places.index)
    # a gemeindefreies Gebiet is told apart from the Gemeinde of its name anyway
    same = ["name", "kreis", "land", "gemeindefrei"]
    for _, group in places[places.duplicated(same, keep=False)].groupby(same):
        verband = group["verband"]
        zusatz.loc[group.index] = verband if verband.is_unique and verband.ne("").all() else group["titel"]
    return zusatz


def convert(rows: pd.DataFrame) -> pd.DataFrame:
    laender = names_by_key(rows, SATZ_LAND, [LAND], lambda _, name: name)
    kreise = names_by_key(rows, SATZ_KREIS, [LAND, RB, KREIS], kreis_name)
    verbaende = names_by_key(rows, SATZ_VERBAND, [LAND, RB, KREIS, VB], verband_name)
    gemeinden = rows[rows[SATZART] == SATZ_GEMEINDE]
    gemeinden = gemeinden[has_coordinates(gemeinden)]
    places = pd.DataFrame(
        {
            # Amtlicher Regionalschlüssel, unique
            "ars": key(gemeinden, [LAND, RB, KREIS, VB, GEM]),
            "name": gemeinden[NAME].map(short_name),
            "kreis": key(gemeinden, [LAND, RB, KREIS]).map(kreise),
            "land": gemeinden[LAND].map(laender),
            "lat": gemeinden[LAT].map(german_float).round(5),
            "lon": gemeinden[LON].map(german_float).round(5),
            "flaeche_km2": gemeinden[FLAECHE].map(german_float).round(2),
            "einwohner": gemeinden[EINWOHNER].fillna("0").astype(int),
            "gemeindefrei": gemeinden[TEXTKENNZEICHEN].isin(TK_GEMEINDEFREI),
            "verband": key(gemeinden, [LAND, RB, KREIS, VB]).map(verbaende).fillna(""),
            "titel": gemeinden[NAME].map(title),
        }
    )
    places.insert(2, "zusatz", distinguish(places))
    return places.drop(columns=["verband", "titel"]).sort_values("ars")


def check(places: pd.DataFrame) -> None:
    """Fails if the converted data is incomplete or implausible, or if the
    maps page can't use it."""
    problems = {
        "without Kreis": places["kreis"].isna(),
        "without Land": places["land"].isna(),
        "in a Land the maps page doesn't know": ~places["land"].isin(static_table_states),
        "with duplicate Regionalschlüssel": places["ars"].duplicated(keep=False),
        "that can't be told apart": places.duplicated(["name", "zusatz", "kreis", "land", "gemeindefrei"], keep=False),
        "outside of Germany": ~places["lat"].between(*GERMANY_LAT) | ~places["lon"].between(*GERMANY_LON),
        # the area sets the zoom level of the map
        "without area": ~(places["flaeche_km2"] > 0),
    }
    for problem, rows in problems.items():
        if rows.any():
            sys.exit(f"Gemeinden {problem}: {', '.join(places.loc[rows, 'name'].head(10))}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("xlsx", type=Path, help="Gemeindeverzeichnis of Destatis (AuszugGV3QAktuell.xlsx)")
    args = parser.parse_args()

    sheets = pd.ExcelFile(args.xlsx).sheet_names
    sheet = next((name for name in sheets if name.startswith(SHEET_PREFIX)), None)
    if sheet is None:
        sys.exit(f"No sheet {SHEET_PREFIX}… in {args.xlsx} (sheets: {', '.join(sheets)})")
    rows = pd.read_excel(args.xlsx, sheet_name=sheet, header=None, dtype=str)
    check_header(rows)
    stand = gebietsstand(rows)
    places = convert(rows)
    check(places)

    skipped = int((rows[SATZART] == SATZ_GEMEINDE).sum()) - len(places)
    with OUTPUT.open("w", encoding="utf-8", newline="") as f:
        f.write(f"# Gemeindeverzeichnis des Statistischen Bundesamtes (Destatis), Gebietsstand {stand}\n")
        places.to_csv(f, index=False)
    print(f"{OUTPUT}: {len(places)} Gemeinden, Gebietsstand {stand} ({skipped} without coordinates left out)")


if __name__ == "__main__":
    main()

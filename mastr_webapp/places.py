"""Gemeinden of Germany for the place search of the maps page.

The list comes with the app (assets/gemeinden.csv, created from the
Gemeindeverzeichnis of Destatis by scripts/gemeinden.py), so a search sends no
request to other services. It has only Gemeinden, no parts of them (e.g. no
Warnemünde, which is part of Rostock).
"""

import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

DATA_FILE = Path(__file__).resolve().parent.parent / "assets" / "gemeinden.csv"

# options shown for an empty search (the biggest Gemeinden) and at most for a search
DEFAULT_OPTIONS = 10
MAX_OPTIONS = 20
# longer searches are cut, they can't match anyway
MAX_QUERY_LENGTH = 60
MAX_QUERY_TOKENS = 5

# the zoom level of a Gemeinde is chosen from its area (see view), within these limits
MIN_ZOOM, MAX_ZOOM = 8.0, 12.0
# A Gemeinde, taken as a square, gets this size on the map: it fits into the
# map on a phone (about 360 px wide), a bigger map shows its surroundings.
PLACE_SIZE_PX = 320
EARTH_CIRCUMFERENCE_KM = 40075

UMLAUTS = (("ä", "ae"), ("ö", "oe"), ("ü", "ue"))


@dataclass(frozen=True)
class Place:
    ars: str  # Amtlicher Regionalschlüssel
    name: str
    land: str
    lat: float
    lon: float
    area_km2: float


def fold(text: str) -> str:
    """The typed text as compared with the spellings: lowercase, umlauts
    spelled out ("München" -> "muenchen"; casefold makes "ß" "ss")."""
    text = text.casefold()
    for umlaut, spelled_out in UMLAUTS:
        text = text.replace(umlaut, spelled_out)
    return text


def spellings(text: str) -> list[str]:
    """The spellings of a name or label that the typed text (see fold) is
    compared with: with umlauts spelled out ("muenchen") and with the base
    letters of all accented letters ("munchen"), each also with "Sankt" for
    "St." and the other way round ("St. Ingbert" is found as "Sankt Ingbert")."""
    base = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    forms = [fold(text), base]
    forms += [re.sub(r"\bst\. ?", "sankt ", form) for form in forms]
    forms += [re.sub(r"\bsankt\b", "st.", form) for form in forms]
    return list(dict.fromkeys(forms))


def label(name: str, zusatz: str, kreis: str, land: str, unincorporated: bool) -> str:
    """Name with what tells the many Gemeinden of the same name apart:
    "Neuenkirchen – Landkreis Diepholz, Niedersachsen", "Garding – Stadt, Kreis
    Nordfriesland, Schleswig-Holstein". The Kreis is left out for kreisfreie
    Städte, the Land for the city states."""
    context = [
        *(["gemeindefreies Gebiet"] if unincorporated else []),
        *([zusatz] if zusatz else []),
        *([kreis] if kreis else []),
        *([land] if land != name else []),
    ]
    return f"{name} – {', '.join(context)}" if context else name


def _load() -> tuple[str, pd.DataFrame]:
    """The Gebietsstand (from the comment in the first line) and the
    Gemeinden, indexed by Regionalschlüssel, biggest first. A search compares
    the typed words with "key" (all spellings of the label) and ranks by
    "name_key" (all spellings of the name, each after a line break)."""
    with DATA_FILE.open(encoding="utf-8") as f:
        match = re.search(r"Gebietsstand (\S+)", f.readline())
        df = pd.read_csv(f, dtype={"ars": str, "zusatz": str, "kreis": str}, keep_default_na=False)
    df["label"] = [
        label(*values) for values in zip(df["name"], df["zusatz"], df["kreis"], df["land"], df["gemeindefrei"])
    ]
    df["key"] = ["\n".join(spellings(text)) for text in df["label"]]
    df["name_key"] = ["\n" + "\n".join(spellings(text)) for text in df["name"]]
    # The dropdown filters the options once more by the typed words (each in
    # the lowercase label, value or search): search has the other spellings.
    df["search"] = [
        "\n".join(form for form in spellings(text) if form != text.lower()) for text in df["label"]
    ]
    df = df.sort_values("einwohner", ascending=False, kind="stable").set_index("ars", drop=False)
    return (match.group(1) if match else "unbekannt"), df


GEBIETSSTAND, _places = _load()


def find(ars: object) -> Place | None:
    """The Gemeinde with the Regionalschlüssel (from the client: anything)."""
    if not isinstance(ars, str) or ars not in _places.index:
        return None
    row = _places.loc[ars]
    return Place(ars, row["name"], row["land"], float(row["lat"]), float(row["lon"]), float(row["flaeche_km2"]))


def _options(df: pd.DataFrame) -> list[dict]:
    return [
        {"label": label, "value": ars, **({"search": search} if search else {})}
        for label, ars, search in zip(df["label"], df["ars"], df["search"])
    ]


def search(query: str | None, selected: object = None) -> list[dict]:
    """Dropdown options for the typed text: the Gemeinden whose label contains
    every word of it, those whose name starts with its first word first, then
    those with a word of the name starting with it, the biggest first within
    each group.
    Without text, the biggest Gemeinden. The selected Gemeinde is always
    included: the dropdown shows only the label of a value in its options."""
    tokens = fold((query or "")[:MAX_QUERY_LENGTH]).split()[:MAX_QUERY_TOKENS]
    if not tokens:
        matches = _places.head(DEFAULT_OPTIONS)
    else:
        mask = pd.Series(True, index=_places.index)
        for token in tokens:
            mask &= _places["key"].str.contains(token, regex=False)
        matches = _places[mask]
        # ranked by the first word: "halle saale" finds "Halle (Saale)" first
        starts = matches["name_key"].str.contains("\n" + tokens[0], regex=False)
        word_starts = matches["name_key"].str.contains(r"[\s(/-]" + re.escape(tokens[0]), regex=True)
        rank = 2 - starts.astype(int) - word_starts.astype(int)
        # stable: within a rank, the order by population stays
        matches = matches.assign(rank=rank).sort_values("rank", kind="stable").head(MAX_OPTIONS)
    if isinstance(selected, str) and selected in _places.index and selected not in matches.index:
        matches = pd.concat([matches, _places.loc[[selected]]])
    return _options(matches)


def view(place: Place) -> tuple[dict, float]:
    """Center and zoom level of the map for the Gemeinde: its center, the zoom
    level from its area, taken as a square of PLACE_SIZE_PX (web mercator: the
    world is 512 px wide at zoom 0 and EARTH_CIRCUMFERENCE_KM * cos(latitude)
    long at the latitude of the Gemeinde)."""
    side_km = max(math.sqrt(place.area_km2), 0.1)
    world_km = EARTH_CIRCUMFERENCE_KM * math.cos(math.radians(place.lat))
    zoom = math.log2(PLACE_SIZE_PX * world_km / (512 * side_km))
    return {"lat": place.lat, "lon": place.lon}, max(MIN_ZOOM, min(zoom, MAX_ZOOM))

"""Configuration of the columns shown in the static data table.

TABLE_DISPLAY_COLUMNS defines which columns of the exported CSV files are
displayed in the web UI, in the given order, and their column headers. The
names are the column names of the mastr-tool exports (CSV header / Parquet
column names); the CSV names are shown on mouse over a header, they are the
names in the downloads.

Configuration rules:
- Column names are matched case-insensitively against the CSV headers (the
  headers are lowercased by PostgreSQL).
- Columns that do not exist in a CSV are skipped silently, so renaming or
  removing columns in mastr-tool does not break the table.
- Leave the configuration empty to display all columns of the CSV, with
  their CSV names as headers.

NUMERIC_DISPLAY_COLUMNS lists the displayed columns with numeric values. The
CSV files are read as text, so that values such as postcodes keep their
leading zeros; these columns are converted to numbers for display, so that
sorting and filters such as "> 3000" compare numerically. Names are matched
case-insensitively as well.

The downloads of the table (menu "Herunterladen") always provide all
columns of the underlying CSV, independent of this configuration.
"""

import pandas as pd

TABLE_DISPLAY_COLUMNS = {
    # identity & dates; the name column differs between the power and the
    # gas units (see map_fields.NAME_COLUMNS)
    "NameStromerzeugungseinheit": "Name",
    "NameGaserzeugungseinheit": "Name",
    "NameGasspeicher": "Name",
    "NameGasverbrauchsseinheit": "Name",
    "EinheitMastrNummer": "MaStR-Nr. der Einheit",
    "DatumLetzteAktualisierung": "Letzte Aktualisierung",
    "Registrierungsdatum": "Registrierung",
    "Inbetriebnahmedatum": "Inbetriebnahme",
    "GeplantesInbetriebnahmedatum": "Geplante Inbetriebnahme",
    "DatumEndgueltigeStilllegung": "Endgültige Stilllegung",
    # status & verification
    "EinheitBetriebsstatus": "Betriebsstatus",
    "NetzbetreiberpruefungStatus": "Netzbetreiberprüfung",
    "NetzbetreiberpruefungDatum": "Netzbetreiberprüfung am",
    # location
    "Bundesland": "Bundesland",
    "Landkreis": "Landkreis",
    "Gemeinde": "Gemeinde",
    "Postleitzahl": "Postleitzahl",
    "Ort": "Ort",
    "Strasse": "Straße",
    "Hausnummer": "Hausnummer",
    "Laengengrad": "Längengrad",
    "Breitengrad": "Breitengrad",
    "UTM_zone": "UTM-Zone",
    "UTM_ost": "UTM-Ost",
    "UTM_nord": "UTM-Nord",
    # wind technique, with the power of all power units
    "Hersteller": "Hersteller",
    "Typenbezeichnung": "Typenbezeichnung",
    "Nabenhoehe": "Nabenhöhe (m)",
    "Rotordurchmesser": "Rotordurchmesser (m)",
    "Bruttoleistung": "Bruttoleistung (kW)",
    "Nettonennleistung": "Nettonennleistung (kW)",
    "WindAnLandOderAufSee": "An Land oder auf See",
    "Seelage": "Seelage",
    "NameWindpark": "Windpark",
    "Kraftwerksnummer": "Kraftwerksnummer",
    "Nachtkennzeichnung": "Nachtkennzeichnung",
    "Rotorblattenteisungssystem": "Rotorblattenteisungssystem",
    # technique of the other power units, in the order and with the labels
    # of the map details (map_fields.py)
    "NameKraftwerk": "Kraftwerk",
    "NameKraftwerksblock": "Kraftwerksblock",
    "Energietraeger": "Energieträger",
    "Hauptbrennstoff": "Hauptbrennstoff",
    "Biomasseart": "Biomasseart",
    "Technologie": "Technologie",
    "ArtDerWasserkraftanlage": "Art der Wasserkraftanlage",
    "ArtDesZuflusses": "Art des Zuflusses",
    # technique of the gas units (the exports don't state the units of the quantities)
    "Erzeugungsleistung": "Erzeugungsleistung",
    "Speicherart": "Speicherart",
    "MaximalNutzbaresArbeitsgasvolumen": "Max. nutzbares Arbeitsgasvolumen",
    "MaximaleEinspeicherleistung": "Max. Einspeicherleistung",
    "MaximaleAusspeicherleistung": "Max. Ausspeicherleistung",
    "DurchschnittlicherBrennwert": "Durchschnittlicher Brennwert",
    "MaximaleGasbezugsleistung": "Max. Gasbezugsleistung",
    "EinheitDientDerStromerzeugung": "Dient der Stromerzeugung",
    # grid
    "AnschlussAnHoechstOderHochSpannung": "Anschluss an Höchst-/Hochspannung",
    "FernsteuerbarkeitNb": "Fernsteuerbar (Netzbetreiber)",
    "FernsteuerbarkeitDv": "Fernsteuerbar (Direktvermarkter)",
    "Einspeisungsart": "Einspeisungsart",
    # operator
    "Marktakteur_Firmenname": "Betreiber (Firma)",
    "Marktakteur_MarktakteurNachname": "Betreiber (Nachname)",
    "Marktakteur_Ort": "Betreiber (Ort)",
    "Marktakteur_Bundesland": "Betreiber (Bundesland)",
    "Marktakteur_Land": "Betreiber (Land)",
}

NUMERIC_DISPLAY_COLUMNS = [
    "Laengengrad",
    "Breitengrad",
    "UTM_zone",
    "UTM_ost",
    "UTM_nord",
    "Nabenhoehe",
    "Rotordurchmesser",
    "Bruttoleistung",
    "Nettonennleistung",
    "Erzeugungsleistung",
    "MaximalNutzbaresArbeitsgasvolumen",
    "MaximaleEinspeicherleistung",
    "MaximaleAusspeicherleistung",
    "DurchschnittlicherBrennwert",
    "MaximaleGasbezugsleistung",
]


_LABELS = {name.lower(): label for name, label in TABLE_DISPLAY_COLUMNS.items()}


def column_label(column: str) -> str:
    """Header of a displayed column (given by its CSV name): its configured
    label, else the CSV name."""
    return _LABELS.get(column.lower(), column)


def select_display_columns(df: pd.DataFrame) -> list[str]:
    """Return the columns to display for the given dataframe, in configured order.

    Column names are matched case-insensitively (the CSV headers are
    lowercased by PostgreSQL); the actual dataframe column names are returned.
    Unknown names are skipped; an empty configuration shows all columns.
    """
    if not TABLE_DISPLAY_COLUMNS:
        return list(df.columns)
    actual_names = {name.lower(): name for name in df.columns}
    return [actual_names[name.lower()] for name in TABLE_DISPLAY_COLUMNS if name.lower() in actual_names]


def to_display_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Return the displayed part of a dataframe read as text.

    Selects the display columns, turns empty cells into missing values (the
    table sorts them last and sends them as null) and converts the numeric
    display columns to numbers. A numeric column is left as text if any of
    its values is not a number, so no value is hidden.
    """
    display_df = df[select_display_columns(df)]
    display_df = display_df.mask(display_df == "")
    numeric_names = {name.lower() for name in NUMERIC_DISPLAY_COLUMNS}
    for column in display_df.columns:
        if column.lower() in numeric_names:
            numbers = pd.to_numeric(display_df[column], errors="coerce")
            if numbers.count() == display_df[column].count():
                display_df[column] = numbers
    return display_df

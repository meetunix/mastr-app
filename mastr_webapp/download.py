import dash_bootstrap_components as dbc
from dash import Input, Output, callback, dcc, html
from dash.exceptions import PreventUpdate

from .constants import (
    DEFAULT_ENTITY_VALUE,
    ENTITY_MAP,
    MASTR_STATIC_EXPORTS_PUBLIC_URL,
    MASTR_STATIC_EXPORTS_URL,
    WIND_ENTITES,
    DownloadFormats,
    EnergySources,
)
from .layout import field, icon, page_header
from .strings import download_format_names
from .util import format_mib, get_download_public_url, get_download_url
from .util_web import cached_file_size_mib

DB_DUMP_FILE = "mastr-latest.sql"

# the dropdown values (from the client) that are accepted
SOURCES = {es.value: es for es in EnergySources}
FORMATS = {fm.value: fm for fm in DownloadFormats}

download_div = dbc.Container(
    id="div-download",
    fluid=True,
    children=[
        page_header(
            "Downloads",
            [
                (
                    "Hier stehen Datenauszüge der Energieträger Wind, Solar, Biomasse, Wasser, "
                    "Geothermie/Grubengas/Druckentspannung, Stromspeicher, Kernkraft, Verbrennung, Gaserzeuger, "
                    "Gasspeicher, Gasverbraucher und Stromverbraucher in verschiedenen Formaten bereit, außerdem "
                    "ein vollständiger Datenbank-Auszug mit "
                ),
                html.Strong("allen"),
                " Tabellen aus dem Marktstammdatenregister.",
            ],
        ),
        html.Section(
            [
                html.H2("Datenauszug eines Energieträgers", className="section-title"),
                # the selection and its download button, one below the other in a panel
                html.Div(
                    [
                        field(
                            "Energieträger",
                            dcc.Dropdown(
                                [es.value for es in EnergySources],
                                value=EnergySources.WIND.value,
                                id="dropdown-download-source",
                                searchable=False,
                                clearable=False,
                            ),
                        ),
                        field(
                            "Gebiet",
                            dcc.Dropdown(
                                [{"label": v, "value": k} for k, v in WIND_ENTITES.items()],
                                value=DEFAULT_ENTITY_VALUE,
                                id="dropdown-download-entity",
                                searchable=False,
                                clearable=False,
                            ),
                        ),
                        field(
                            "Format",
                            dcc.Dropdown(
                                [{"label": name, "value": fm.value} for fm, name in download_format_names.items()],
                                value=DownloadFormats.CSV.value,
                                id="dropdown-download-format",
                                searchable=False,
                                clearable=False,
                            ),
                        ),
                        dbc.Button(
                            [
                                icon("download"),
                                html.Span("Herunterladen", id="button-dynamic-download-label", className="ms-2"),
                            ],
                            id="button-dynamic-download",
                            color="primary",
                            disabled=True,
                        ),
                    ],
                    className="form-panel",
                ),
            ],
            className="page-section",
        ),
        html.Section(
            [
                html.H2("Vollständiger Datenbank-Auszug", className="section-title"),
                html.P(
                    [
                        (
                            "Das vollständige Marktstammdatenregister in einem alternativen Format: ein "
                            "zstd-komprimiertes "
                        ),
                        html.Code("pg_dump"),
                        (
                            "-Archiv aller Tabellen. Es wird wie die Datenauszüge der Energieträger täglich neu "
                            "erzeugt. Zum Einspielen wird mindestens PostgreSQL 16 benötigt: "
                        ),
                        html.Code("pg_restore -U mastr -d mastr --clean mastr-latest.sql"),
                        " — ein direktes Einlesen mit psql ist wegen des Binärformats nicht möglich.",
                    ],
                    className="text-measure",
                ),
                dbc.Button(
                    [icon("database"), html.Span("Datenbank-Auszug", id="button-db-dump-label", className="ms-2")],
                    id="button-db-dump",
                    color="primary",
                    outline=True,
                    disabled=True,
                ),
            ],
            className="page-section",
        ),
    ],
)


@callback(
    Output("button-db-dump", "href"),
    Output("button-db-dump-label", "children"),
    Output("button-db-dump", "disabled"),
    Input("url", "pathname"),
)
def set_db_dump_button(pathname):
    """The button of the database dump (the complete database extract),
    with the file size; disabled until the first pipeline run has created
    the dump."""
    file_size = cached_file_size_mib(MASTR_STATIC_EXPORTS_URL + DB_DUMP_FILE)
    if file_size is None:
        return None, "Datenbank-Auszug (nicht verfügbar)", True
    return (
        MASTR_STATIC_EXPORTS_PUBLIC_URL + DB_DUMP_FILE,
        f"Datenbank-Auszug herunterladen ({format_mib(file_size)})",
        False,
    )


@callback(
    Output("dropdown-download-entity", "options"),
    Output("dropdown-download-entity", "value"),
    Input("dropdown-download-source", "value"),
)
def set_download_entity(value):
    if value not in SOURCES:
        raise PreventUpdate
    options = [{"label": v, "value": k} for k, v in ENTITY_MAP[SOURCES[value]].items()]
    return options, DEFAULT_ENTITY_VALUE


@callback(
    Output("button-dynamic-download", "href"),
    Output("button-dynamic-download-label", "children"),
    Output("button-dynamic-download", "disabled"),
    Input("dropdown-download-source", "value"),
    Input("dropdown-download-entity", "value"),
    Input("dropdown-download-format", "value"),
)
def set_download_dynamic_button(source, entity_key, format):
    """The download button of the selection, with the file size; disabled if
    the file is not available."""
    # the entity may still be the one of the previous energy source, until
    # set_download_entity has replaced it
    entities = ENTITY_MAP[SOURCES[source]] if source in SOURCES else {}
    if entity_key not in entities or format not in FORMATS:
        return None, "Keine Übereinstimmung", True
    download_format = FORMATS[format]
    name = download_format_names[download_format]
    url = get_download_url(SOURCES[source], entities[entity_key], download_format)
    file_size = cached_file_size_mib(url)
    if file_size is None:
        return None, f"{name} nicht verfügbar", True
    public_url = get_download_public_url(SOURCES[source], entities[entity_key], download_format)
    return public_url, f"{name} herunterladen ({format_mib(file_size)})", False

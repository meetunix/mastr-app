import os
import threading
from datetime import datetime

import dash_bootstrap_components as dbc
from dash import Dash, html, dcc, callback, Input, Output
from dash.dcc import Dropdown, Store

import mastr_webapp.tables as mastr_tables
from mastr_webapp.banner import announce_when_ready
from mastr_webapp.download import download_div
from mastr_webapp.glossar import glossar_div
from mastr_webapp.impressum import impressum_div, _app_version
from mastr_webapp.maps import maps_div
from mastr_webapp.strings import *
from mastr_webapp.tile_server import tile_server_div
from mastr_webapp.util_web import shared_client as mastr_static
from mastr_webapp.welcome import welcome_modal

app = Dash(__name__, title="MaStR-App", suppress_callback_exceptions=True)
server = app.server


dropdown_source = Dropdown(
    static_table_sources,
    EnergySources.WIND.value,
    id="dropdown-table-source",
    searchable=False,
    clearable=False,
    style={"fontSize": "1.15rem"},
)

dropdown_state = Dropdown(
    static_table_states,
    static_table_states[0],
    id="state-table-dropdown",
    searchable=False,
    clearable=False,
    style={"fontSize": "1.15rem"},
)

div_static_table = dbc.Container(
    [
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.H3(
                            "Tabellen",
                            className="border-bottom pb-3 mb-3",
                        ),
                        html.P(
                            "Übersicht der Anlagen aus dem Marktstammdatenregister der Bundesnetzagentur.",
                            className="text-muted fs-5 mb-3",
                        ),
                        html.Div(
                            [
                                html.Label(
                                    "Zeitstempel MaStR-Daten:",
                                    className="col-form-label",
                                    style={"width": "16em", "display": "inline-block"},
                                ),
                                html.Label("NA", id="label-dump-timestamp"),
                            ],
                            title="Datum an dem der MaStR-Datenauszug bei der Bundesnetzagentur erstellt wurde.",
                        ),
                        html.Div(
                            [
                                html.Label(
                                    "Zeitpunkt Import: ",
                                    className="col-form-label",
                                    style={"width": "16em", "display": "inline-block"},
                                ),
                                html.Label("NA", id="label-import-timestamp"),
                            ],
                            title="Zeitpunkt an dem die MaStR-Daten importiert wurden.",
                        ),
                    ]
                )
            ]
        ),
        dbc.Row(
            [
                dbc.Col(
                    html.Label(
                        "Energieträger:",
                        className="col-form-label fs-5",
                    ),
                    width="auto",
                    style={"paddingRight": "0"},
                ),
                dbc.Col(
                    dropdown_source,
                    width="auto",
                    style={"width": "340px", "paddingBottom": "10px", "paddingTop": "10px", "paddingLeft": "0.5rem"},
                ),
                dbc.Col(
                    html.Label(
                        "Bundesland:",
                        className="col-form-label fs-5",
                    ),
                    width="auto",
                    style={"paddingRight": "0"},
                ),
                dbc.Col(
                    dropdown_state,
                    width="auto",
                    style={"width": "340px", "paddingBottom": "10px", "paddingTop": "10px", "paddingLeft": "0.5rem"},
                ),
            ],
            align="center",
        ),
        dbc.Row(
            dbc.Col(
                html.Div(
                    id="div-static-table",
                    children=[
                        dcc.Loading(
                            id="loading-table-1",
                            children=[
                                # the callback replaces the whole table on every
                                # table switch, so filter, sort and selection
                                # start fresh for the new table
                                html.Div(
                                    id="static-table-container",
                                    children=[mastr_tables.get_static_table()],
                                )
                            ],
                            type="circle",
                            className="mb-5",
                        ),
                    ],
                )
            )
        ),
        dbc.Row(
            dbc.Col(
                html.Div(id="div-static-buttons", children=mastr_tables.get_static_table_download())
            )
        ),
        dbc.Row(dbc.Col(html.Div(id="static-download-message", className="mt-3"))),
        Store(id="stored-static-table"),
        Store(id="stored-selected-rows"),
    ],
    fluid=True,
)

# Update your layout: Add dcc.Location
app.layout = dbc.Container(
    [
        dcc.Location(id="url", refresh=False),
        dbc.Navbar(
            dbc.Container(
                [
                    dbc.NavbarBrand("MaStR-App", href="/", className="me-5"),
                    dbc.Nav(
                        [
                            dbc.NavLink("Tabellen", href="/tabellen", id="nav-tabellen"),
                            dbc.NavLink("Karten", href="/karten", id="nav-karten"),
                            dbc.NavLink("Downloads", href="/download", id="nav-download"),
                            dbc.NavLink("Tile-Server", href="/tile-server", id="nav-tile-server"),
                        ],
                        navbar=True,
                        className="me-auto",
                        style={"fontSize": "1.15rem"},
                    ),
                ],
                fluid=True,
            ),
            dark=False,
            color="light",
            # the Flatly theme pads the navbar by 1rem
            className="mb-4 py-1",
        ),
        html.Div(id="import-timestamp", className="text-muted small mb-2", style={"display": "none"}),
        html.Div(id="page-content"),
        dcc.Store(id="welcome-shown", data=False, storage_type="local"),
        welcome_modal,
        html.Footer(
            dbc.Container(
                html.P(
                    [
                        f"MaStR-App v{_app_version() or '?'}",
                        " · ",
                        "Daten: Marktstammdatenregister der Bundesnetzagentur",
                        " · ",
                        html.A("Impressum", href="/impressum", className="text-decoration-none"),
                        " · ",
                        html.A("Glossar", href="/glossar", className="text-decoration-none"),
                        " · ",
                        html.A("Code", href="https://codeberg.org/nachtsieb/mastr-app", className="text-decoration-none"),
                    ],
                    className="text-muted mb-0",
                ),
                fluid=True,
            ),
            className="border-top mt-5 py-3",
        ),
    ],
    fluid=True,
)

# URL PATH -> content mapping
PAGE_CONTENT = {
    "tab-1-static-table": div_static_table,
    "tab-2-maps": maps_div,
    "tab-3-downloads": download_div,
    "tab-4-glossar": glossar_div,
    "tab-5-tile-server": tile_server_div,
    "tab-10-impressum": impressum_div,
}

# URL PATH <-> TAB VALUE mapping
TAB_PATHS = {
    "/": "tab-1-static-table",
    "/static": "tab-1-static-table",
    "/tabellen": "tab-1-static-table",
    "/karten": "tab-2-maps",
    "/karte": "tab-2-maps",
    "/downloads": "tab-3-downloads",
    "/download": "tab-3-downloads",
    "/glossar": "tab-4-glossar",
    "/tile-server": "tab-5-tile-server",
    "/impressum": "tab-10-impressum",
}


def import_timestamp_text() -> str:
    try:
        return datetime.fromisoformat(mastr_static.query_get(IMPORT_TIMESTAMP_URL).strip()).strftime("%d.%m.%Y %H:%M Uhr")
    except Exception:
        return "unbekannt"


@callback(
    Output("page-content", "children"),
    Input("url", "pathname"),
    prevent_initial_call=False,
)
def render_page(pathname):
    tab = TAB_PATHS.get(pathname, "tab-1-static-table")
    return PAGE_CONTENT[tab]


@callback(
    Output("import-timestamp", "children"),
    Output("import-timestamp", "style"),
    Input("url", "pathname"),
    prevent_initial_call=False,
)
def refresh_import_timestamp(pathname):
    tab = TAB_PATHS.get(pathname, "tab-1-static-table")
    if tab not in ("tab-2-maps", "tab-3-downloads", "tab-5-tile-server"):
        return "", {"display": "none"}
    return ["Letzter Import: ", import_timestamp_text()], {"display": "block"}


@callback(
    Output("nav-tabellen", "active"),
    Output("nav-karten", "active"),
    Output("nav-download", "active"),
    Output("nav-tile-server", "active"),
    Input("url", "pathname"),
    prevent_initial_call=False,
)
def set_active_nav(pathname):
    tab = TAB_PATHS.get(pathname, "tab-1-static-table")
    return (
        tab == "tab-1-static-table",
        tab == "tab-2-maps",
        tab == "tab-3-downloads",
        tab == "tab-5-tile-server",
    )

@callback(
    Output("label-dump-timestamp", "children"),
    Output("label-import-timestamp", "children"),
    Input("dropdown-table-source", "value"),
    Input("state-table-dropdown", "value"),
)
def dump_label_refresh(source, value):
    try:
        import_time = datetime.fromisoformat(mastr_static.query_get(IMPORT_TIMESTAMP_URL).strip())
        import_time = import_time.strftime("%d.%m.%Y %H:%M Uhr")
        dump_date = datetime.fromisoformat(mastr_static.query_get(DUMP_DATE_URL).strip())
        dump_date = dump_date.strftime("%d.%m.%Y")
    except Exception:
        import_time = "unbekannt"
        dump_date = "unbekannt"
    return dump_date, import_time


if __name__ == "__main__":
    host, port = os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8050"))
    url = f"http://{host}:{port}/"
    # debug mode runs this module twice (Flask's reloader); only the serving
    # child process prints the banner
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        threading.Thread(target=announce_when_ready, args=(url, url), daemon=True).start()
    app.run(host=host, port=port, debug=True)
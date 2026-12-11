import json
import os
import threading

import dash_bootstrap_components as dbc
from dash import Dash, Input, Output, callback, clientside_callback, dcc, html

from mastr_webapp.banner import announce_when_ready
from mastr_webapp.download import download_div
from mastr_webapp.glossar import glossar_div
from mastr_webapp.impressum import _app_version, impressum_div
from mastr_webapp.layout import page_header
from mastr_webapp.maps import maps_div
from mastr_webapp.navigation import NAV_LINKS, THEME_SCRIPT, navbar
from mastr_webapp.start import start_div
from mastr_webapp.tables import tables_div
from mastr_webapp.tile_server import tile_server_div

APP_TITLE = "MaStR-App"
# The title names the page (see PAGE_TITLES), also while callbacks run:
# Dash's "Updating..." would end up as the title of pages in the history.
app = Dash(__name__, title=APP_TITLE, update_title=None, suppress_callback_exceptions=True)
# the theme is set in the head, before the page is shown (see navigation.py)
app.index_string = app.index_string.replace("{%css%}", "{%css%}\n        " + THEME_SCRIPT)
server = app.server

app.layout = html.Div(
    [
        dcc.Location(id="url", refresh=False),
        navbar,
        html.Main(id="page-content", className="page-content"),
        html.Footer(
            dbc.Container(
                html.P(
                    [
                        f"MaStR-App v{_app_version() or '?'}",
                        " · ",
                        "Daten: Marktstammdatenregister der Bundesnetzagentur",
                        " · ",
                        # the date of the data (navigation.refresh_data_status)
                        html.Span(id="footer-data-status"),
                        " · ",
                        dcc.Link("Impressum", href="/impressum"),
                        " · ",
                        dcc.Link("Glossar", href="/glossar"),
                        " · ",
                        html.A("Code", href="https://codeberg.org/nachtsieb/mastr-app"),
                    ],
                    className="mb-0",
                ),
                fluid=True,
            ),
            className="app-footer",
        ),
    ],
    className="app",
)

# URL path -> page; the aliases of a path show the same page
PAGES = {
    "/": start_div,
    "/static": tables_div,
    "/tabellen": tables_div,
    "/karten": maps_div,
    "/karte": maps_div,
    "/downloads": download_div,
    "/download": download_div,
    "/glossar": glossar_div,
    "/tile-server": tile_server_div,
    "/impressum": impressum_div,
}


# shown for unknown paths, e.g. mistyped or outdated links
not_found_div = dbc.Container(
    [
        page_header("Seite nicht gefunden", "Unter dieser Adresse gibt es keine Seite."),
        html.P(dcc.Link("Zur Startseite", href="/"), className="mt-3"),
    ],
    fluid=True,
)


def page_of(pathname: str | None):
    """The page of the path, also with slashes at its end ("/tabellen/")."""
    return PAGES.get((pathname or "").rstrip("/") or "/", not_found_div)


# the same in the browser: the path without slashes at its end
JS_PATH = '(pathname || "").replace(/\\/+$/, "") || "/"'


@callback(
    Output("page-content", "children"),
    Input("url", "pathname"),
    prevent_initial_call=False,
)
def render_page(pathname):
    return page_of(pathname)


# The title of the browser tab names the page, so tabs, the history and
# bookmarks can be told apart: "Tabellen – MaStR-App", the start page only
# "MaStR-App" (in the browser: {path: title}, also for the aliases).
PAGE_NAMES = {**{path: label for _, path, label, _ in NAV_LINKS}, "/impressum": "Impressum"}
PAGE_TITLES = {
    path: next((f"{name} – {APP_TITLE}" for named, name in PAGE_NAMES.items() if PAGES[named] is page), APP_TITLE)
    for path, page in PAGES.items()
}
NOT_FOUND_TITLE = f"Seite nicht gefunden – {APP_TITLE}"
clientside_callback(
    f"""
    function (pathname) {{
        document.title = {json.dumps(PAGE_TITLES)}[{JS_PATH}] ?? {json.dumps(NOT_FOUND_TITLE)};
    }}
    """,
    Input("url", "pathname"),
)

# The link of the page shown is marked, also for an alias of its path (in
# the browser: {path: id of the link}); no link on an unknown path.
ACTIVE_LINKS = {
    path: link_id for path, page in PAGES.items() for link_id, link_path, *_ in NAV_LINKS if page is PAGES[link_path]
}
clientside_callback(
    f"""
    function (pathname) {{
        const active = {json.dumps(ACTIVE_LINKS)}[{JS_PATH}];
        return {json.dumps([link_id for link_id, *_ in NAV_LINKS])}.map((id) => id === active);
    }}
    """,
    *[Output(link_id, "active") for link_id, *_ in NAV_LINKS],
    Input("url", "pathname"),
)


if __name__ == "__main__":
    host, port = os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8050"))
    url = f"http://{host}:{port}/"
    # debug mode runs this module twice (Flask's reloader); only the serving
    # child process prints the banner
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        threading.Thread(target=announce_when_ready, args=(url, url), daemon=True).start()
    app.run(host=host, port=port, debug=True)

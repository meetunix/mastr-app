import json
import os
import threading

import dash_bootstrap_components as dbc
from dash import Dash, Input, Output, callback, clientside_callback, dcc, html

from mastr_webapp.banner import announce_when_ready
from mastr_webapp.download import download_div
from mastr_webapp.glossar import glossar_div
from mastr_webapp.impressum import _app_version, impressum_div
from mastr_webapp.maps import maps_div
from mastr_webapp.navigation import NAV_LINKS, THEME_SCRIPT, data_status_store, navbar
from mastr_webapp.start import start_div
from mastr_webapp.tables import tables_div
from mastr_webapp.tile_server import tile_server_div

app = Dash(__name__, title="MaStR-App", suppress_callback_exceptions=True)
# the theme is set in the head, before the page is shown (see navigation.py)
app.index_string = app.index_string.replace("{%css%}", "{%css%}\n        " + THEME_SCRIPT)
server = app.server

app.layout = html.Div(
    [
        dcc.Location(id="url", refresh=False),
        navbar,
        data_status_store,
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

# URL path -> page; unknown paths show the start page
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


def page_of(pathname: str):
    return PAGES.get(pathname, start_div)


@callback(
    Output("page-content", "children"),
    Input("url", "pathname"),
    prevent_initial_call=False,
)
def render_page(pathname):
    return page_of(pathname)


# The link of the page shown is marked, also for an alias of its path (in
# the browser: {path: id of the link}).
ACTIVE_LINKS = {
    path: link_id for path, page in PAGES.items() for link_id, link_path, *_ in NAV_LINKS if page is PAGES[link_path]
}
clientside_callback(
    f"""
    function (pathname) {{
        const active = {json.dumps(ACTIVE_LINKS)}[pathname];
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

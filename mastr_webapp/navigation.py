"""Navigation bar of all pages: the links to the pages (behind a menu button
on small screens), the date of the data and the switch between the light and
the dark theme."""

import logging
import time
from datetime import datetime

import dash_bootstrap_components as dbc
from dash import Input, Output, State, callback, clientside_callback, html
from requests import RequestException

from .constants import DUMP_DATE_URL, IMPORT_TIMESTAMP_URL
from .layout import icon
from .util_web import MastrWebException, shared_client

logger = logging.getLogger(__name__)

# (id, path, label, icon) of the pages in the navigation bar
NAV_LINKS = [
    ("nav-tabellen", "/tabellen", "Tabellen", "table"),
    ("nav-karten", "/karten", "Karten", "map"),
    ("nav-download", "/download", "Downloads", "download"),
    ("nav-tile-server", "/tile-server", "Tile-Server", "layers"),
    ("nav-glossar", "/glossar", "Glossar", "book"),
]

# The theme is set before the page is rendered (THEME_SCRIPT, in the head of
# the page), so a dark page doesn't flash light while it loads. It follows
# the system setting unless the user has chosen the other theme with the
# switch (stored in the browser).
THEME_STORAGE_KEY = "mastr-theme"
THEME_SCRIPT = f"""<script>
(function () {{
    var media = window.matchMedia("(prefers-color-scheme: dark)");
    function apply() {{
        var theme = null;
        try {{
            theme = localStorage.getItem("{THEME_STORAGE_KEY}");
        }} catch (e) {{}}
        if (theme !== "light" && theme !== "dark") {{
            theme = media.matches ? "dark" : "light";
        }}
        document.documentElement.setAttribute("data-bs-theme", theme);
    }}
    apply();
    media.addEventListener("change", apply);
}})();
</script>"""

# The switch shows the theme it switches to (styles.css shows one of both),
# named by its text: shown in the menu of small screens, else only to screen
# readers (styles.css).
theme_switch = html.Button(
    [
        html.Span(
            [icon("moon-stars"), html.Span("Dunkles Design", className="theme-label")], className="theme-to-dark"
        ),
        html.Span([icon("sun"), html.Span("Helles Design", className="theme-label")], className="theme-to-light"),
    ],
    id="theme-switch",
    type="button",
    className="btn nav-link theme-switch",
    title="Zwischen hellem und dunklem Design wechseln",
)

navbar = dbc.Navbar(
    dbc.Container(
        [
            # Counts the clicks on the brand, which closes the menu (dbc.NavbarBrand
            # has no n_clicks); without a box of its own, so the layout stays.
            html.Div(
                dbc.NavbarBrand("MaStR-App", href="/"), id="navbar-brand", n_clicks=0, style={"display": "contents"}
            ),
            html.Button(
                html.Span(className="navbar-toggler-icon"),
                id="navbar-toggler",
                type="button",
                className="navbar-toggler",
                **{"aria-label": "Menü", "aria-controls": "navbar-collapse", "aria-expanded": "false"},
            ),
            dbc.Collapse(
                [
                    dbc.Nav(
                        [
                            dbc.NavLink([icon(name), html.Span(label, className="ms-2")], href=path, id=link_id)
                            for link_id, path, label, name in NAV_LINKS
                        ],
                        navbar=True,
                        className="me-auto",
                    ),
                    html.Div(
                        [
                            html.Span(
                                [icon("calendar-check"), html.Span(id="data-status-date", className="ms-2")],
                                id="data-status",
                                className="navbar-text",
                            ),
                            theme_switch,
                        ],
                        className="navbar-end",
                    ),
                ],
                id="navbar-collapse",
                is_open=False,
                navbar=True,
            ),
        ],
        fluid=True,
    ),
    expand="lg",
    # the colors of the theme (styles.css), not the light or dark navbar of dbc
    color=None,
    dark=False,
    className="app-navbar",
)

# The dates change once a day; they are read again after this time. A date
# that can't be read is tried again sooner, but not with every page: an
# unreachable server would delay every page by the timeouts.
DATE_TTL_SECONDS = 300
FAILED_DATE_TTL_SECONDS = 60
_dates: dict[str, tuple[float, datetime | None]] = {}  # {url: (read at, date or None)}


def fetch_date(url: str, date_format: str) -> str | None:
    """The ISO date or time in the file at the URL, formatted; None if it
    can't be read. (Concurrent requests may read it twice, which is harmless.)"""
    now = time.monotonic()
    read_at, date = _dates.get(url, (None, None))
    ttl = DATE_TTL_SECONDS if date is not None else FAILED_DATE_TTL_SECONDS
    if read_at is None or now - read_at >= ttl:
        try:
            date = datetime.fromisoformat(shared_client.query_get(url).strip())
        except (RequestException, MastrWebException, ValueError) as e:
            logger.warning("Could not read the date at %s: %s", url, e)
            date = None
        _dates[url] = (now, date)
    return date.strftime(date_format) if date is not None else None


def describe_data(dump_date: str | None, import_time: str | None) -> str:
    """'Auszug vom 07.12.2026, importiert am 08.12.2026 um 03:12 Uhr', without
    the unknown parts."""
    parts = [
        *([f"Auszug vom {dump_date}"] if dump_date else []),
        *([f"importiert am {import_time}"] if import_time else []),
    ]
    return ", ".join(parts) or "unbekannt"


# The navigation bar shows the date of the data, with its description
# (describe_data) on mouse over, the footer the description. Checked with
# every page shown (see fetch_date).
@callback(
    Output("data-status-date", "children"),
    Output("data-status", "title"),
    Output("footer-data-status", "children"),
    Input("url", "pathname"),
)
def refresh_data_status(pathname):
    dump_date = fetch_date(DUMP_DATE_URL, "%d.%m.%Y")
    description = describe_data(dump_date, fetch_date(IMPORT_TIMESTAMP_URL, "%d.%m.%Y um %H:%M Uhr"))
    return f"Datenstand {dump_date or 'unbekannt'}", f"Datenstand: {description}", f"Stand: {description}"


# The menu closes when a page is chosen, also the page already shown (on the
# start page, the brand doesn't change the path).
clientside_callback(
    """
    function (togglerClicks, pathname, ...rest) {
        const isOpen = rest[rest.length - 1];
        const toggled = dash_clientside.callback_context.triggered.some(
            (trigger) => trigger.prop_id === "navbar-toggler.n_clicks"
        );
        const open = toggled ? !isOpen : false;
        return [open, String(open)];
    }
    """,
    Output("navbar-collapse", "is_open"),
    Output("navbar-toggler", "aria-expanded"),
    Input("navbar-toggler", "n_clicks"),
    Input("url", "pathname"),
    Input("navbar-brand", "n_clicks"),
    *[Input(link_id, "n_clicks") for link_id, *_ in NAV_LINKS],
    State("navbar-collapse", "is_open"),
    prevent_initial_call=True,
)

# Switches the theme; the choice is stored only if it differs from the system
# setting, so the page follows the system again when the user switches back.
clientside_callback(
    f"""
    function (nClicks) {{
        const root = document.documentElement;
        const theme = root.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
        root.setAttribute("data-bs-theme", theme);
        const system = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
        try {{
            if (theme === system) {{
                localStorage.removeItem("{THEME_STORAGE_KEY}");
            }} else {{
                localStorage.setItem("{THEME_STORAGE_KEY}", theme);
            }}
        }} catch (e) {{}}
    }}
    """,
    Input("theme-switch", "n_clicks"),
    prevent_initial_call=True,
)

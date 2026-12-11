import logging
import math
import time

import dash_bootstrap_components as dbc
import pandas as pd
import plotly.graph_objects as go
from dash import ALL, Input, Output, Patch, State, callback, clientside_callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate

from . import database, places
from .constants import EnergySources
from .layout import filter_bar, filter_field, icon, page_header
from .map_fields import as_kw, detail_values, eeg_values, name_column, title_suffix_column, unit_title
from .strings import MAP_GERMANY, map_sources, map_sources_without_germany, map_states
from .units import fetch_map_units, fetch_unit, has_eeg

logger = logging.getLogger(__name__)

# colors of the Flatly theme, in legend order
STATUS_COLORS = {
    "In Betrieb": "#18bc9c",
    "In Planung": "#3498db",
    "Vorübergehend stillgelegt": "#f39c12",
    "Endgültig stillgelegt": "#95a5a6",
}
OTHER_STATUS_COLOR = "#2c3e50"
SELECTED_COLOR = "#e74c3c"

GERMANY_CENTER = {"lat": 51.16, "lon": 10.45}
# The initial zoom level fits the points into the map as large as the browser
# shows it (see map_size). Without a size from the browser, this one is
# assumed: a tablet's.
MAP_WIDTH_PX = 700
MAP_HEIGHT_PX = 600
# a size from the browser outside these bounds (phones to 8K screens) is cut
MIN_MAP_PX, MAX_MAP_PX = 200, 8000


def german_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def map_size(selection: dict) -> tuple[float, float]:
    """Width and height of the map in pixels, as measured in the browser (the
    selection of the client: anything), within sane bounds; the assumed size
    if the browser hasn't measured it."""

    def pixels(value, default: int) -> float:
        if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
            return default
        return min(max(value, MIN_MAP_PX), MAX_MAP_PX)

    return pixels(selection.get("width"), MAP_WIDTH_PX), pixels(selection.get("height"), MAP_HEIGHT_PX)


def map_view(
    lat: pd.Series, lon: pd.Series, width: float = MAP_WIDTH_PX, height: float = MAP_HEIGHT_PX
) -> tuple[dict, float]:
    """Center and zoom level that show (nearly) all points on a map of the
    given size in pixels.

    The outer 1% of the coordinates on each side is ignored, so a single
    misplaced unit (e.g. swapped coordinates) doesn't zoom out to Europe.
    """
    if lat.empty:
        return GERMANY_CENTER, 5
    lat_min, lat_max = lat.quantile([0.01, 0.99])
    lon_min, lon_max = lon.quantile([0.01, 0.99])
    center = {"lat": float(lat_min + lat_max) / 2, "lon": float(lon_min + lon_max) / 2}
    # web mercator: the world is 512px wide at zoom 0, and a degree of
    # latitude is 1/cos(latitude) times as high as a degree of longitude
    lon_span = max(lon_max - lon_min, 0.01)
    lat_span = max(lat_max - lat_min, 0.01) / math.cos(math.radians(center["lat"]))
    zoom = min(math.log2(width * 360 / (512 * lon_span)), math.log2(height * 360 / (512 * lat_span)))
    return center, max(3.0, min(zoom - 0.3, 12.0))


def map_points(df: pd.DataFrame, source: EnergySources) -> pd.DataFrame:
    """The units of the map (see fetch_map_units): MaStR number, coordinates,
    status, title and net power as text ("" if unknown)."""

    def text(column: str) -> pd.Series:
        return df[column] if column in df.columns else pd.Series("", index=df.index, dtype=str)

    unit_ids = text("einheitmastrnummer")
    names, suffixes = text(name_column(source).lower()), text(title_suffix_column(source).lower())
    titles = [unit_title(*values) for values in zip(names, suffixes, unit_ids)]
    power = text("nettonennleistung")
    if "nettonennleistung" in df.columns:
        power = power.map(lambda value: "" if pd.isna(value) else as_kw(value))
    return pd.DataFrame(
        {
            "id": unit_ids,
            # float32 is precise to about 0.3 m and halves the coordinates in the figure
            "lat": df["breitengrad"].astype("float32"),
            "lon": df["laengengrad"].astype("float32"),
            "status": text("einheitbetriebsstatus"),
            "title": pd.Series(titles, index=df.index, dtype=str),
            "power": power,
        }
    )


def map_statuses(points: pd.DataFrame) -> list[str]:
    """The operating statuses of the points, in legend order: one trace each."""
    statuses = [s for s in STATUS_COLORS if s in set(points["status"])]
    return statuses + sorted(set(points["status"]) - set(STATUS_COLORS))


def map_figure(
    points: pd.DataFrame | None = None, revision: str = "", view: tuple[dict, float] | None = None
) -> go.Figure:
    """OpenStreetMap with one trace per operating status (see map_statuses),
    shown and hidden with the legend of map_legend. The first trace marks
    the selected unit below its point; the click callback moves it. The map
    shows the given view (center, zoom), by default all points."""
    figure = go.Figure(
        go.Scattermap(
            lat=[],
            lon=[],
            mode="markers",
            marker={"size": 22, "color": SELECTED_COLOR, "opacity": 0.7},
            hoverinfo="skip",
            showlegend=False,
        )
    )
    if points is None:
        points = pd.DataFrame(columns=["id", "lat", "lon", "status", "title", "power"])
    for status in map_statuses(points):
        group = points[points["status"] == status]
        label = status or "Ohne Status"
        has_power = bool(group["power"].ne("").any())
        figure.add_trace(
            go.Scattermap(
                lat=group["lat"],
                lon=group["lon"],
                customdata=group["id"],
                # The markup and the status are in the template, once per
                # trace: Dash escapes "<", ">" and "/" in the JSON (6 bytes
                # each), markup per point would double the size of the figure.
                hovertext=group["title"],
                text=group["power"] if has_power else None,
                hovertemplate=f"<b>%{{hovertext}}</b><br>{label}{'<br>%{text}' if has_power else ''}<extra></extra>",
                mode="markers",
                marker={"size": 9, "color": STATUS_COLORS.get(status, OTHER_STATUS_COLOR), "opacity": 0.85},
                name=label,
            )
        )
    center, zoom = view or map_view(points["lat"], points["lon"])
    figure.update_layout(
        map={"style": "open-street-map", "center": center, "zoom": zoom},
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        # the legend is HTML (map_legend): plotly can't align the numbers
        showlegend=False,
        # the view (zoom, pan) is kept while the selection marker moves and
        # reset for a new selection
        uirevision=revision,
    )
    return figure


def map_legend(points: pd.DataFrame, total: int) -> html.Table | None:
    """Legend over the map: a row per operating status (a click hides or
    shows its trace) and the counts of the selection, all numbers
    right-aligned in one column. The name of a status is a toggle button,
    for the keyboard and screen readers (pressed: its units are shown)."""
    if points.empty:
        return None

    def row(marker, label: str, number: int, **props) -> html.Tr:
        return html.Tr(
            [html.Td(marker), html.Td(label), html.Td(german_int(number), className="map-legend-number")], **props
        )

    rows = [
        row(
            html.Span(
                className="map-legend-dot", style={"backgroundColor": STATUS_COLORS.get(status, OTHER_STATUS_COLOR)}
            ),
            # Only the row counts the clicks, also those on the button (and
            # Enter or Space on it), which bubble up to the row: if the
            # button counted them too, a click would toggle twice.
            html.Button(
                status or "Ohne Status",
                id={"type": "map-legend-toggle", "index": index},
                type="button",
                className="map-legend-toggle",
                **{"aria-pressed": "true"},
            ),
            int((points["status"] == status).sum()),
            # the trace of the status (after the selection marker)
            id={"type": "map-legend-status", "index": index},
            className="map-legend-status",
            title="Klicken zum Aus- oder Einblenden",
            n_clicks=0,
        )
        for index, status in enumerate(map_statuses(points), start=1)
    ]
    rows += [
        html.Tr(html.Td(colSpan=3), className="map-legend-separator"),
        row(None, "In der Datenbank", total),
        row(None, "Angezeigt", len(points)),
        row(None, "Ohne Koordinaten", total - len(points)),
    ]
    return html.Table(html.Tbody(rows), className="map-legend")


def eeg_section(
    row: dict[str, str], source: EnergySources, eeg: dict[str, str] | None
) -> tuple[str, list[tuple[str, str]] | str] | None:
    """The EEG section of a unit (both rows from fetch_unit): the configured
    fields of its EEG plant, or a message why there are none. None if there
    is no EEG data for the energy source."""
    if not has_eeg(source):
        return None
    title = "EEG-Anlage"
    eeg_number = row.get("eegmastrnummer", "").strip()
    if not eeg_number:
        return title, "Der Einheit ist keine EEG-Anlage zugeordnet."
    if eeg is None:
        return title, f"Zur EEG-Anlage {eeg_number} sind keine Daten vorhanden."
    return title, eeg_values(eeg, source)


def unit_details(
    row: dict[str, str], source: EnergySources, eeg: tuple[str, list[tuple[str, str]] | str] | None = None
) -> dbc.Card:
    """Card with the configured 24 fields of a unit (row with lowercase
    column names), grouped into sections, and the EEG section (see
    eeg_section) at the end. A section is a list of (label, value) pairs or
    a message."""
    sections = detail_values(row, source)
    (_, unit_id), (_, status) = sections[0][1][1:3]
    title = unit_title(
        row.get(name_column(source).lower(), ""), row.get(title_suffix_column(source).lower(), ""), unit_id
    )
    body = []
    for section, fields in [*sections, *([eeg] if eeg else [])]:
        body.append(html.H6(section, className="text-uppercase text-muted small mt-3 mb-1"))
        if isinstance(fields, str):
            body.append(html.P(fields, className="text-muted small mb-0"))
            continue
        body.append(
            dbc.Table(
                html.Tbody([html.Tr([html.Th(label), html.Td(value)]) for label, value in fields]),
                size="sm",
                className="unit-details-table mb-0",
            )
        )
    lat, lon = row.get("breitengrad", ""), row.get("laengengrad", "")
    links = [
        html.A(
            ["Auf OpenStreetMap ansehen ", icon("box-arrow-up-right")],
            href=f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}",
            target="_blank",
            rel="noopener noreferrer",
            className="me-3",
        ),
        html.A(
            ["In OpenInfraMap ansehen ", icon("box-arrow-up-right")],
            href=f"https://openinframap.org/#16/{lat}/{lon}",
            target="_blank",
            rel="noopener noreferrer",
        ),
    ]
    return dbc.Card(
        [
            dbc.CardHeader(
                [
                    html.H5(title, className="mb-1"),
                    dbc.Badge(status, color=STATUS_COLORS.get(status, OTHER_STATUS_COLOR), className="me-2"),
                    html.Span(unit_id, className="text-muted small"),
                ]
            ),
            dbc.CardBody(body, className="pt-0"),
            dbc.CardFooter(links, className="small"),
        ]
    )


def state_options(source: str) -> list[dict]:
    """The states and all of Germany, which is disabled for the energy
    sources with too many units."""
    too_many = source in map_sources_without_germany
    return [
        {"label": f"{state} – zu viele Einheiten", "value": state, "disabled": True}
        if state == MAP_GERMANY and too_many
        else {"label": state, "value": state}
        for state in map_states
    ]


dropdown_map_source = dcc.Dropdown(
    map_sources,
    EnergySources.WIND.value,
    id="dropdown-map-source",
    searchable=False,
    clearable=False,
)

dropdown_map_state = dcc.Dropdown(
    state_options(EnergySources.WIND.value),
    map_states[0],
    id="dropdown-map-state",
    searchable=False,
    clearable=False,
)

# The options follow the typed text (search_places). A selected Gemeinde is
# cleared right after the map has moved there (sync_selection): with a value,
# the dropdown would focus it when opened instead of the search field.
dropdown_map_place = dcc.Dropdown(
    places.search(None),
    None,
    id="dropdown-map-place",
    placeholder="Gemeinde suchen …",
    clearable=False,
    maxHeight=320,
    labels={
        "select_all": "Alle auswählen",
        "deselect_all": "Keine auswählen",
        "selected_count": "{num_selected} ausgewählt",
        "search": "Name der Gemeinde",
        "clear_search": "Suche löschen",
        "clear_selection": "Auswahl löschen",
        "no_options_found": "Keine Gemeinde gefunden",
    },
)

# Mode bar without the button that sends the figure to Plotly Cloud (the
# page talks to no third party but the tile server of OpenStreetMap), with
# German tooltips: plotly has no German locale built in, a locale script
# would be another request.
MAP_CONFIG = {
    "scrollZoom": True,
    "displaylogo": False,
    "showSendToCloud": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d"],
    "locale": "de",
    "locales": {
        "de": {
            "dictionary": {
                "Download plot as a PNG": "Karte als PNG herunterladen",
                "Pan": "Verschieben",
                "Zoom in": "Vergrößern",
                "Zoom out": "Verkleinern",
                "Reset view": "Ansicht zurücksetzen",
            }
        }
    },
}

MAP_LEAD = "Standorte der Anlagen aus dem Marktstammdatenregister der Bundesnetzagentur."
CLICK_HINT = "Eine Einheit anklicken, um ihre wichtigsten Daten anzuzeigen."

maps_layout = dbc.Container(
    [
        page_header("Karten", MAP_LEAD),
        filter_bar(
            filter_field("Energieträger", dropdown_map_source),
            filter_field("Bundesland", dropdown_map_state),
            filter_field(
                "Gemeinde",
                dropdown_map_place,
                title="Gemeinden aus dem Gemeindeverzeichnis des Statistischen Bundesamtes, ohne Ortsteile",
            ),
        ),
        # database unavailable or being updated
        html.Div(id="map-message"),
        # Regionalschlüssel of a Gemeinde in another state: update_map shows it
        # when it loads the map of that state
        dcc.Store(id="map-place-target"),
        # the selected energy source and state, with the size of the map in the
        # browser: the input of update_map
        dcc.Store(id="map-selection"),
        # the hint of a map with units, until the map is loaded (no shift of the map)
        html.P(CLICK_HINT, id="map-caption", className="map-caption"),
        # The details of a clicked unit are shown over the right side of the
        # map, on small screens at the bottom of the window (styles.css).
        html.Div(
            [
                dcc.Loading(
                    html.Div(
                        [
                            dcc.Graph(
                                id="map-graph",
                                figure=map_figure(),
                                config=MAP_CONFIG,
                                responsive=True,
                                style={"height": "100%"},
                            ),
                            # the legend can be folded, it covers a part of a small map
                            html.Details(
                                [html.Summary("Legende"), html.Div(id="map-legend")],
                                id="map-legend-box",
                                open=True,
                                hidden=True,
                                className="map-legend-box",
                            ),
                        ],
                        className="map-container",
                        # gets the focus when the details are closed (close_unit_details)
                        tabIndex="-1",
                    ),
                    type="circle",
                    # selecting a unit patches the figure quickly; no spinner for that
                    delay_show=300,
                ),
                html.Div(
                    [
                        html.Button(
                            id="map-unit-close",
                            type="button",
                            className="btn-close map-unit-close",
                            title="Schließen",
                            **{"aria-label": "Details schließen"},
                        ),
                        html.Div(id="map-unit-details"),
                    ],
                    id="map-unit-panel",
                    hidden=True,
                    className="map-unit-panel",
                    role="region",
                    **{"aria-label": "Daten der ausgewählten Einheit"},
                ),
            ],
            className="map-area",
        ),
    ],
    fluid=True,
)

# all data of the maps page comes from the database
no_database_layout = dbc.Container(
    [
        page_header("Karten", MAP_LEAD),
        dbc.Alert(
            "Die Karten sind nicht verfügbar: Für diese Installation ist keine Verbindung zur Datenbank eingerichtet.",
            color="warning",
        ),
    ],
    fluid=True,
)

maps_div = maps_layout if database.is_configured() else no_database_layout


def database_alert(error: database.DatabaseUnavailable) -> dbc.Alert:
    if isinstance(error, database.DatabaseUpdating):
        return dbc.Alert(
            "Die Datenbank wird gerade aktualisiert. Bitte in einigen Minuten erneut versuchen.", color="warning"
        )
    return dbc.Alert("Die Datenbank ist derzeit nicht erreichbar. Bitte später erneut versuchen.", color="danger")


def check_selection(source, state) -> None:
    """The dropdown values come from the client; only the offered ones are accepted."""
    if source not in map_sources or state not in map_states:
        raise PreventUpdate
    if state == MAP_GERMANY and source in map_sources_without_germany:
        raise PreventUpdate


def place_on_map(place: places.Place | None, state: str) -> bool:
    """Whether the map of the state (or of all of Germany) shows the Gemeinde."""
    return place is not None and state in (MAP_GERMANY, place.land)


def map_revision(source: str, state: str, place: places.Place | None = None) -> str:
    """uirevision of the map: a new value resets the view (zoom, pan) to the
    one of the figure, the same value keeps the view of the user. Every move
    to a Gemeinde gets a new one, also to the same Gemeinde again after the
    user has moved the map."""
    return f"{source}|{state}|{place.ars}|{time.time_ns()}" if place else f"{source}|{state}"


# A selected Gemeinde moves the map there and is cleared (see
# dropdown_map_place): on the map of the state (or all of Germany) only the
# view changes, a Gemeinde in another state selects its state, whose map
# update_map loads and shows at the Gemeinde (map-place-target). All of
# Germany is not offered for some energy sources; if it is selected, the
# first state is selected instead.
@callback(
    Output("dropdown-map-state", "options"),
    Output("dropdown-map-state", "value"),
    Output("dropdown-map-place", "value"),
    Output("map-graph", "figure", allow_duplicate=True),
    Output("map-place-target", "data", allow_duplicate=True),
    Input("dropdown-map-source", "value"),
    Input("dropdown-map-place", "value"),
    State("dropdown-map-state", "value"),
    prevent_initial_call=True,
)
def sync_selection(source, place_id, state):
    if source not in map_sources or state not in map_states:
        raise PreventUpdate
    if ctx.triggered_id == "dropdown-map-source":
        if state == MAP_GERMANY and source in map_sources_without_germany:
            return state_options(source), map_states[0], no_update, no_update, no_update
        return state_options(source), no_update, no_update, no_update, no_update
    place = places.find(place_id)
    if place is None:
        raise PreventUpdate
    if not place_on_map(place, state):
        return no_update, place.land, None, no_update, place.ars
    center, zoom = places.view(place)
    figure = Patch()
    figure["layout"]["map"]["center"] = center
    figure["layout"]["map"]["zoom"] = zoom
    figure["layout"]["uirevision"] = map_revision(source, state, place)
    return no_update, no_update, None, figure, no_update


@callback(
    Output("dropdown-map-place", "options"),
    Input("dropdown-map-place", "search_value"),
    State("dropdown-map-place", "value"),
    prevent_initial_call=True,
)
def search_places(query, place_id):
    return places.search(query if isinstance(query, str) else None, place_id)


COORDINATES_HINT = "Das MaStR veröffentlicht Koordinaten erst ab 30 kW Nettonennleistung."


def map_caption(shown: int, total: int) -> str:
    """Note above the map; the counts are in the legend (not shown without units on the map)."""
    if total == 0:
        return "Für diese Auswahl sind keine Einheiten registriert."
    if shown == 0:
        return f"Keine der {german_int(total)} Einheiten hat Koordinaten. {COORDINATES_HINT}"
    if shown < total:
        return f"{CLICK_HINT} Einheiten ohne Koordinaten fehlen auf der Karte. {COORDINATES_HINT}"
    return CLICK_HINT


# The initial view of a map depends on its size, which only the browser
# knows: a new selection goes to update_map with the size of the map. Only a
# new selection loads a map, resizing the window doesn't.
clientside_callback(
    """
    async function (source, state) {
        // when the page is shown, the map may not be rendered yet
        let map = document.querySelector(".map-container");
        for (let i = 0; i < 20 && !map?.offsetWidth; i++) {
            await new Promise((resolve) => setTimeout(resolve, 25));
            map = document.querySelector(".map-container");
        }
        return {source, state, width: map?.offsetWidth, height: map?.offsetHeight};
    }
    """,
    Output("map-selection", "data"),
    Input("dropdown-map-source", "value"),
    Input("dropdown-map-state", "value"),
)


# A new selection replaces the whole figure and closes the details of the
# previous selection's unit; the view starts fresh, at the target Gemeinde of
# sync_selection if there is one. The Gemeinde search is disabled while the
# map loads: a Gemeinde selected meanwhile would move the old figure, which
# the new one replaces.
@callback(
    Output("map-graph", "figure"),
    Output("map-caption", "children"),
    Output("map-unit-panel", "hidden"),
    Output("map-message", "children"),
    Output("map-legend", "children"),
    Output("map-legend-box", "hidden"),
    Output("map-place-target", "data"),
    Input("map-selection", "data"),
    State("map-place-target", "data"),
    running=[(Output("dropdown-map-place", "disabled"), True, False)],
)
def update_map(selection, target):
    if not isinstance(selection, dict):
        raise PreventUpdate
    source, state = selection.get("source"), selection.get("state")
    check_selection(source, state)
    place = places.find(target)
    if not place_on_map(place, state):
        place = None
    try:
        df, total = fetch_map_units(EnergySources(source), None if state == MAP_GERMANY else state)
    except database.DatabaseUnavailable as e:
        logger.warning("Could not load the units of %s in %s: %s", source, state, e)
        return map_figure(), None, True, database_alert(e), None, True, None
    points = map_points(df, EnergySources(source))
    view = places.view(place) if place else map_view(points["lat"], points["lon"], *map_size(selection))
    figure = map_figure(points, map_revision(source, state, place), view)
    legend = map_legend(points, total)
    return figure, map_caption(len(points), total), True, None, legend, legend is None, None


# a click on a status in the legend hides or shows its units; the legend is
# rebuilt with every new selection, so the clicks start at 0 with every map
@callback(
    Output("map-graph", "figure", allow_duplicate=True),
    Output({"type": "map-legend-status", "index": ALL}, "className"),
    Output({"type": "map-legend-toggle", "index": ALL}, "aria-pressed"),
    Input({"type": "map-legend-status", "index": ALL}, "n_clicks"),
    State({"type": "map-legend-status", "index": ALL}, "id"),
    prevent_initial_call=True,
)
def toggle_statuses(clicks, ids):
    # a new legend calls this too (its rows are new inputs): nothing to toggle
    if not any(clicks):
        raise PreventUpdate
    figure, classes, pressed = Patch(), [], []
    for n_clicks, legend_id in zip(clicks, ids):
        hidden = (n_clicks or 0) % 2 == 1
        figure["data"][legend_id["index"]]["visible"] = not hidden
        classes.append("map-legend-status map-legend-hidden" if hidden else "map-legend-status")
        pressed.append("false" if hidden else "true")
    return figure, classes, pressed


# the unit is looked up by its MaStR number, so the details are still found
# if the database has been updated since the map was loaded
@callback(
    Output("map-unit-details", "children"),
    Output("map-unit-panel", "hidden", allow_duplicate=True),
    Output("map-graph", "figure", allow_duplicate=True),
    Input("map-graph", "clickData"),
    State("dropdown-map-source", "value"),
    State("dropdown-map-state", "value"),
    prevent_initial_call=True,
)
def show_unit_details(click_data, source, state):
    points = (click_data or {}).get("points") or []
    unit_id = points[0].get("customdata") if points else None
    if not isinstance(unit_id, str):
        raise PreventUpdate
    check_selection(source, state)
    source = EnergySources(source)
    try:
        unit = fetch_unit(source, unit_id)
    except database.DatabaseUnavailable as e:
        logger.warning("Could not load unit %s: %s", unit_id, e)
        return database_alert(e), False, no_update
    if unit is None:
        alert = dbc.Alert(
            "Die Einheit ist in den aktuellen Daten nicht mehr enthalten. Bitte die Seite neu laden.", color="warning"
        )
        return alert, False, no_update
    row, eeg = unit
    # moves the selection marker (the first trace) below the clicked point
    selection = Patch()
    selection["data"][0]["lat"] = [points[0].get("lat")]
    selection["data"][0]["lon"] = [points[0].get("lon")]
    return unit_details(row, source, eeg_section(row, source, eeg)), False, selection


# Closing the details removes the selection marker. The click is forgotten,
# so a click on the same unit shows its details again.
@callback(
    Output("map-unit-panel", "hidden", allow_duplicate=True),
    Output("map-graph", "figure", allow_duplicate=True),
    Output("map-graph", "clickData"),
    Input("map-unit-close", "n_clicks"),
    prevent_initial_call=True,
)
def close_unit_details(n_clicks):
    selection = Patch()
    selection["data"][0]["lat"] = []
    selection["data"][0]["lon"] = []
    return True, selection, None


# Escape closes the details like their close button, while they are shown;
# not if it closes the list of a dropdown, which prevents its default.
clientside_callback(
    """
    function (hidden) {
        window.mastrCloseDetails ??= (event) => {
            if (event.key === "Escape" && !event.defaultPrevented) {
                document.getElementById("map-unit-close")?.click();
            }
        };
        document.removeEventListener("keydown", window.mastrCloseDetails);
        if (hidden === false) {
            document.addEventListener("keydown", window.mastrCloseDetails);
        }
    }
    """,
    Input("map-unit-panel", "hidden"),
)

# The close button disappears with the details; the focus goes back to the
# map instead of getting lost.
clientside_callback(
    """
    function (nClicks) {
        document.querySelector(".map-container")?.focus({preventScroll: true});
    }
    """,
    Input("map-unit-close", "n_clicks"),
    prevent_initial_call=True,
)

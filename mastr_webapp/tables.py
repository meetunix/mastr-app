import logging
from datetime import datetime

import dash_bootstrap_components as dbc
import pandas as pd
from dash import Input, Output, State, callback, clientside_callback, dcc, html, no_update
from dash.dash_table import DataTable
from dash.exceptions import PreventUpdate

from .constants import DownloadFormats, EnergySources
from .layout import filter_bar, filter_field, icon, page_header
from .strings import download_format_names, static_table_sources, static_table_states
from .table_columns import column_label, to_display_frame
from .util import format_mib, get_download_url, replace_filetype_on_url, to_public_url
from .util_web import MastrWebException, cached_file_size_mib, cached_read_csv, get_dataframe_version

logger = logging.getLogger(__name__)

# Colors of the table: the variables of the Bootstrap theme, so the table
# follows the light and the dark theme. dash-table's own colors are set in
# styles.css.
TABLE_STYLE = {
    "style_header": {
        "backgroundColor": "var(--bs-tertiary-bg)",
        "color": "var(--bs-emphasis-color)",
        "fontWeight": "bold",
        "borderBottom": "1px solid var(--bs-border-color)",
    },
    "style_filter": {"backgroundColor": "var(--bs-body-bg)", "color": "var(--bs-body-color)"},
    "style_data": {
        "backgroundColor": "var(--bs-body-bg)",
        "color": "var(--bs-body-color)",
        "borderBottom": "1px solid var(--bs-border-color-translucent)",
    },
    "style_data_conditional": [
        {"if": {"row_index": "odd"}, "backgroundColor": "var(--bs-tertiary-bg)"},
        # the clicked cell and the cells selected with the shift key
        {
            "if": {"state": "active"},
            "backgroundColor": "rgba(var(--app-accent-rgb), 0.15)",
            "border": "1px solid var(--app-accent)",
        },
        {
            "if": {"state": "selected"},
            "backgroundColor": "rgba(var(--app-accent-rgb), 0.1)",
            "border": "1px solid rgba(var(--app-accent-rgb), 0.4)",
        },
    ],
    "style_cell": {
        # instead of the light grey lines of the list view
        "borderTop": "1px solid var(--bs-border-color-translucent)",
        "fontSize": "0.875rem",
        "padding": "0.375rem 0.625rem",
        "textAlign": "left",
        "minWidth": "240px",
        "width": "240px",
        "maxWidth": "240px",
        "overflow": "hidden",
        "textOverflow": "ellipsis",
    },
}


# Rows per page: as many as fit into the window below the top of the table,
# at least MIN_PAGE_SIZE (on small screens, the page scrolls), at most
# MAX_PAGE_SIZE (rendering many rows is slow).
DEFAULT_PAGE_SIZE = 20
MIN_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100


def valid_page_size(page_size) -> int:
    """The rows per page of the table shown (from the client: anything), the
    default if they are not a number of rows within the limits."""
    if isinstance(page_size, int) and not isinstance(page_size, bool) and MIN_PAGE_SIZE <= page_size <= MAX_PAGE_SIZE:
        return page_size
    return DEFAULT_PAGE_SIZE


def get_static_table(**props) -> DataTable:
    """Create the static table. Props override the defaults, so the callback
    can build a fully populated, fresh instance on every table switch (a fresh
    instance resets filter, sort and selection)."""
    defaults = dict(
        id="static-table",
        editable=False,
        filter_action="native",
        # "enercon" finds "Enercon GmbH"; the button "Aa" of a column makes it case-sensitive
        filter_options={"placeholder_text": "Filtern …", "case": "insensitive"},
        sort_action="native",
        sort_mode="multi",
        column_selectable="single",
        row_selectable="multi",
        row_deletable=False,
        selected_columns=[],
        selected_rows=[],
        page_action="native",
        page_current=0,
        style_as_list_view=True,
        # until the browser has set the rows that fit into the window
        page_size=DEFAULT_PAGE_SIZE,
        # the columns scroll horizontally within the width of the page
        style_table={"minWidth": "100%", "maxWidth": "100%", "overflowX": "auto"},
        tooltip_delay=500,
        tooltip_duration=None,
        data=[],
        columns=[],
        tooltip_data=[],
        tooltip_header={},
        style_cell_conditional=[],
        **TABLE_STYLE,
    )
    defaults.update(props)
    return DataTable(**defaults)


def text_width(text: str) -> int:
    """Estimated pixel width needed to show the text in a table cell.

    Calibrated against the real rendering (Lato at 0.875rem): texts need
    about 6 to 7.3px per character, also the bold headers; estimated with
    7.5px to be on the safe side, plus 20px cell padding and 16px for the
    sort icon of the headers.
    """
    return round(len(text) * 7.5) + 36


def column_width(name: str) -> int:
    """Estimated pixel width needed to show the full column header. Columns
    never shrink below the default width of 240px."""
    return max(240, text_width(name))


def table_csv_url(source: str, state: str) -> str:
    return get_download_url(EnergySources(source), state, DownloadFormats.CSV)


# the tables the client may export rows of (the URL comes from the client)
TABLE_URLS = {table_csv_url(source, state) for source in static_table_sources for state in static_table_states}


def static_table_url(source, state) -> str:
    """CSV URL of the table selected in the dropdowns.

    The values come from the client, so only the offered sources and states
    are accepted; anything else could make the server load an arbitrary
    (e.g. multi-GB) export.
    """
    if source not in static_table_sources or state not in static_table_states:
        raise PreventUpdate
    return table_csv_url(source, state)


dropdown_source = dcc.Dropdown(
    static_table_sources,
    EnergySources.WIND.value,
    id="dropdown-table-source",
    searchable=False,
    clearable=False,
)

dropdown_state = dcc.Dropdown(
    static_table_states,
    static_table_states[0],
    id="state-table-dropdown",
    searchable=False,
    clearable=False,
)


def menu_item_id(download_format: DownloadFormats) -> str:
    """Id of the menu entry of the whole table in the format: "menu-static-csv"."""
    return f"menu-static-{download_format.name.lower()}"


def download_menu() -> dbc.DropdownMenu:
    """The downloads of the table: the whole table in the formats of the
    exports (links, see update_download_links) and the selected or filtered
    rows as CSV (created by download_selected_rows, download_filtered_rows)."""
    return dbc.DropdownMenu(
        [
            dbc.DropdownMenuItem("Gesamte Tabelle", header=True),
            *[
                dbc.DropdownMenuItem(name, id=menu_item_id(download_format), disabled=True)
                for download_format, name in download_format_names.items()
            ],
            dbc.DropdownMenuItem(divider=True),
            dbc.DropdownMenuItem("Als CSV, mit allen Spalten", header=True),
            dbc.DropdownMenuItem("Ausgewählte Zeilen", id="menu-static-selected", disabled=True),
            dbc.DropdownMenuItem("Gefilterte Zeilen", id="menu-static-filtered", disabled=True),
        ],
        id="menu-static-download",
        label=[icon("download"), html.Span("Herunterladen", className="ms-2")],
        color="primary",
        align_end=True,
    )


# above the table: the numbers of rows, the clearing of the selection and the downloads
table_toolbar = html.Div(
    [
        html.Div(id="static-table-counts", className="table-counts"),
        html.Div(
            [
                # a status region that stays in the page, so screen readers
                # announce its text when it changes
                html.Span(
                    [
                        html.Span(
                            id="static-export-spinner",
                            hidden=True,
                            className="spinner-border spinner-border-sm me-2",
                            **{"aria-hidden": "true"},
                        ),
                        html.Span(id="static-export-status"),
                    ],
                    role="status",
                    className="small text-body-secondary",
                ),
                dbc.Button(
                    [icon("x-lg"), html.Span("Auswahl aufheben", className="ms-2")],
                    id="button-static-erase",
                    color="secondary",
                    outline=True,
                    style={"display": "none"},
                ),
                download_menu(),
            ],
            className="table-actions",
        ),
    ],
    className="table-toolbar",
)

tables_div = dbc.Container(
    [
        page_header(
            "Tabellen",
            "Anlagen aus dem Marktstammdatenregister der Bundesnetzagentur. Die Pfeile neben den Spaltennamen "
            "sortieren, die Zeile darunter filtert, z. B. mit „> 3000“ oder „enercon“.",
        ),
        filter_bar(filter_field("Energieträger", dropdown_source), filter_field("Bundesland", dropdown_state)),
        table_toolbar,
        # messages of the downloads of the menu
        html.Div(id="static-download-message"),
        dcc.Loading(
            # the callback replaces the whole table on every table switch, so
            # filter, sort and selection start fresh for the new table
            html.Div(id="static-table-container", children=[get_static_table()]),
            type="circle",
        ),
        dcc.Download(id="download-static-selected"),
        dcc.Download(id="download-static-filtered"),
        # URL, version and number of rows of the table the client has loaded
        dcc.Store(id="stored-static-table"),
        # size of the window, set when it changes (see the rows per page)
        dcc.Store(id="table-window-size"),
    ],
    fluid=True,
)


# update static table via dropdowns: a fresh table instance is created on every
# switch, so the filter row, sorting and selection start empty for the new table.
# It keeps the rows per page that the browser has fitted into the window, so
# the new table isn't rendered twice (see the rows per page).
@callback(
    Output("static-table-container", "children"),
    Output("stored-static-table", "data"),
    Input("dropdown-table-source", "value"),
    Input("state-table-dropdown", "value"),
    State("static-table", "page_size"),
)
def update_output(source, state, page_size):
    table_url = static_table_url(source, state)
    page_size = valid_page_size(page_size)
    try:
        df, version = cached_read_csv(table_url)
    except MastrWebException as e:
        logger.error("Could not load table %s: %s", table_url, e)
        alert = dbc.Alert("Die Tabelle konnte nicht geladen werden. Bitte später erneut versuchen.", color="danger")
        # an empty table, so the downloads have nothing to export
        return [alert, get_static_table(page_size=page_size)], None
    # only the configured columns are displayed; the full dataframe stays in
    # the cache and is used by the downloads (all columns)
    display_df = to_display_frame(df)
    records = display_df.to_dict("records")
    labels = {column: column_label(column) for column in display_df.columns}
    columns = [{"name": labels[column], "id": column, "deletable": False, "selectable": False} for column in labels]
    # widen columns whose header does not fit the default width of 240px
    widths = {column: column_width(label) for column, label in labels.items()}
    # tooltips only for text that is probably cut off (with an ellipsis);
    # tooltips for all cells would more than double the response size
    tooltip_data = [
        {
            column: {"value": value, "type": "text"}
            for column, value in row.items()
            if isinstance(value, str) and text_width(value) > widths[column]
        }
        for row in records
    ]
    # the CSV names are the names in the downloads
    tooltip_header = {column: f"Spalte in den Downloads: {column}" for column in labels}
    style_cell_conditional = [
        {
            "if": {"column_id": column},
            "minWidth": f"{width}px",
            "width": f"{width}px",
            "maxWidth": f"{width}px",
        }
        for column, width in widths.items()
    ]
    # numbers are right-aligned, so their digits line up (not the headers:
    # the sort icon stays next to the name)
    style_data_conditional = TABLE_STYLE["style_data_conditional"] + [
        {"if": {"column_id": column}, "textAlign": "right"}
        for column in display_df.columns
        if pd.api.types.is_numeric_dtype(display_df[column])
    ]

    table = get_static_table(
        page_size=page_size,
        data=records,
        columns=columns,
        tooltip_data=tooltip_data,
        tooltip_header=tooltip_header,
        style_cell_conditional=style_cell_conditional,
        style_data_conditional=style_data_conditional,
    )
    # the version identifies the data the client sees, for the downloads
    return [table], {"url": table_url, "version": version, "rows": len(records)}


@callback(
    *[
        Output(menu_item_id(download_format), prop)
        for download_format in download_format_names
        for prop in ("href", "children", "disabled")
    ],
    Input("dropdown-table-source", "value"),
    Input("state-table-dropdown", "value"),
)
def update_download_links(source, state):
    """The links to the exports of the table, with their sizes; disabled
    for an export that is not available."""
    table_url = static_table_url(source, state)
    values = []
    for download_format, name in download_format_names.items():
        url = replace_filetype_on_url(table_url, download_format.value)
        size = cached_file_size_mib(url)
        if size is None:
            values += [None, f"{name} (nicht verfügbar)", True]
        else:
            values += [to_public_url(url), f"{name} ({format_mib(size)})", False]
    return values


# The numbers of rows above the table and in the menu, and the button that
# clears the selection (only shown with a selection). In the browser: the
# filtered rows (derived_virtual_indices) are a list of all their indices.
clientside_callback(
    """
    function (filtered, selected, table) {
        const number = (n) => n.toLocaleString("de-DE");
        const units = (n) => `${number(n)} ${n === 1 ? "Einheit" : "Einheiten"}`;
        if (!table) {
            return ["", "Ausgewählte Zeilen", true, "Gefilterte Zeilen", true, {display: "none"}];
        }
        const shown = filtered ? filtered.length : table.rows;
        const chosen = selected ? selected.length : 0;
        let counts = shown === table.rows ? units(table.rows) : `${number(shown)} von ${units(table.rows)} (gefiltert)`;
        if (chosen) {
            counts += ` · ${number(chosen)} ausgewählt`;
        }
        return [
            counts,
            `Ausgewählte Zeilen (${number(chosen)})`,
            chosen === 0,
            `Gefilterte Zeilen (${number(shown)})`,
            shown === 0,
            chosen ? {} : {display: "none"},
        ];
    }
    """,
    Output("static-table-counts", "children"),
    Output("menu-static-selected", "children"),
    Output("menu-static-selected", "disabled"),
    Output("menu-static-filtered", "children"),
    Output("menu-static-filtered", "disabled"),
    Output("button-static-erase", "style"),
    Input("static-table", "derived_virtual_indices"),
    Input("static-table", "selected_rows"),
    Input("stored-static-table", "data"),
)


# Rows per page: as many as fit into the window, measured in the browser
# when a table is loaded and when the window or the page above the table
# changes its size. The first row shown stays on the page shown. Until a table
# has been shown, the heights of its rows are the ones of the styles (Lato,
# 0.875rem).
clientside_callback(
    f"""
    function (table, windowSize, pageCurrent, pageSize) {{
        if (!window.mastrTableResize) {{
            let timer;
            window.mastrTableResize = () => {{
                clearTimeout(timer);
                timer = setTimeout(() => {{
                    // only on the tables page (a dcc.Store has no element)
                    if (document.getElementById("static-table-container")) {{
                        dash_clientside.set_props("table-window-size", {{data: [innerWidth, innerHeight]}});
                    }}
                }}, 150);
            }};
            window.addEventListener("resize", window.mastrTableResize);
            window.mastrTableObserver = new ResizeObserver(window.mastrTableResize);
        }}
        const container = document.getElementById("static-table-container");
        if (!container) {{
            return [dash_clientside.no_update, dash_clientside.no_update];
        }}
        // The table moves when something above it changes its height, e.g. the
        // dropdowns or the web font loaded after the first fit: the page is observed.
        const page = container.closest(".container-fluid");
        if (page && window.mastrTablePage !== page) {{
            window.mastrTablePage = page;
            window.mastrTableObserver.disconnect();
            window.mastrTableObserver.observe(page);
        }}
        const height = (selector, fallback) =>
            container.querySelector(selector)?.getBoundingClientRect().height || fallback;
        const scroller = container.querySelector(".dash-spreadsheet-container");
        const scrollbar = scroller ? scroller.offsetHeight - scroller.clientHeight : 0;
        const top = container.getBoundingClientRect().top + window.scrollY;
        const free = innerHeight - top - height("th.dash-header", 30) - height("th.dash-filter", 30)
            - height(".previous-next-container", 41) - scrollbar - 16;
        const rows = Math.floor(free / height("td.dash-cell", 32));
        const size = Math.min(Math.max(rows, {MIN_PAGE_SIZE}), {MAX_PAGE_SIZE});
        if (size === pageSize) {{
            return [dash_clientside.no_update, dash_clientside.no_update];
        }}
        const firstRow = (pageCurrent || 0) * (pageSize || size);
        return [size, Math.floor(firstRow / size)];
    }}
    """,
    Output("static-table", "page_size"),
    Output("static-table", "page_current"),
    Input("stored-static-table", "data"),
    Input("table-window-size", "data"),
    State("static-table", "page_current"),
    State("static-table", "page_size"),
)


def row_numbers(rows) -> list[int]:
    """The rows (from the client) as sorted row numbers, in the order of the
    table; no update for anything else than a non-empty list of row numbers."""
    if not isinstance(rows, list) or not rows:
        raise PreventUpdate
    if not all(isinstance(row, int) and not isinstance(row, bool) and row >= 0 for row in rows):
        raise PreventUpdate
    return sorted(rows)


def send_rows(stored_table, rows: list[int]):
    """CSV download of the given rows (all columns) of the table the client
    has loaded, and the message to show above the table (None on success).
    The table (URL and version, see update_output) comes from the client:
    only the tables of the page are loaded."""
    url = stored_table.get("url") if isinstance(stored_table, dict) else None
    if not isinstance(url, str) or url not in TABLE_URLS:
        raise PreventUpdate
    try:
        df = get_dataframe_version(url, stored_table.get("version"))
    except MastrWebException as e:
        logger.error("Could not load table %s for export: %s", url, e)
        return no_update, download_alert(
            "Der Export ist derzeit nicht möglich. Bitte später erneut versuchen.", "danger"
        )
    # None: the upstream data has changed since the client loaded the table
    if df is None or max(rows) >= len(df):
        return no_update, download_alert(
            "Die Daten dieser Tabelle wurden inzwischen aktualisiert. "
            "Bitte die Seite neu laden und die Auswahl erneut treffen.",
            "warning",
        )
    filename = f"mastr-tool-export-{datetime.now().strftime('%Y-%m-%d_%H%M%S')}.csv"
    return dcc.send_data_frame(df.iloc[rows].to_csv, filename, index=False), None


def download_alert(message: str, color: str) -> dbc.Alert:
    return dbc.Alert(message, color=color, dismissable=True, duration=15000)


# a download message refers to the previous table, so it is removed on switch
@callback(
    Output("static-download-message", "children", allow_duplicate=True),
    Input("dropdown-table-source", "value"),
    Input("state-table-dropdown", "value"),
    prevent_initial_call=True,
)
def clear_download_message(source, state):
    return None


# while an export is created, the menu is disabled and a note is shown
EXPORT_RUNNING = [
    (Output("static-export-spinner", "hidden"), False, True),
    (Output("static-export-status", "children"), "Export wird erstellt …", None),
    (Output("menu-static-download", "disabled"), True, False),
]


# download selected rows
@callback(
    Output("download-static-selected", "data"),
    Output("static-download-message", "children", allow_duplicate=True),
    Input("menu-static-selected", "n_clicks"),
    State("static-table", "selected_rows"),
    State("stored-static-table", "data"),
    running=EXPORT_RUNNING,
    prevent_initial_call=True,
)
def download_selected_rows(n_clicks, selected_rows, stored_table):
    if not n_clicks:
        raise PreventUpdate
    return send_rows(stored_table, row_numbers(selected_rows))


# download filtered rows, in the order of the table (not the sorting of the client)
@callback(
    Output("download-static-filtered", "data"),
    Output("static-download-message", "children", allow_duplicate=True),
    Input("menu-static-filtered", "n_clicks"),
    State("static-table", "derived_virtual_indices"),
    State("stored-static-table", "data"),
    running=EXPORT_RUNNING,
    prevent_initial_call=True,
)
def download_filtered_rows(n_clicks, filtered_rows, stored_table):
    if not n_clicks:
        raise PreventUpdate
    return send_rows(stored_table, row_numbers(filtered_rows))


# The button disappears with the selection; the focus goes on to the menu
# instead of getting lost.
clientside_callback(
    """
    function (nClicks) {
        document.querySelector("#menu-static-download .dropdown-toggle")?.focus();
    }
    """,
    Input("button-static-erase", "n_clicks"),
    prevent_initial_call=True,
)


# erase selected rows
@callback(
    Output("static-table", "selected_rows"),
    Input("button-static-erase", "n_clicks"),
    prevent_initial_call=True,
)
def erase_selected_rows(n_clicks):
    if not n_clicks:
        raise PreventUpdate
    return []

"""Start page: what the app offers, with a card per page, and the date of the data."""

import dash_bootstrap_components as dbc
from dash import Input, Output, clientside_callback, dcc, html

from .layout import icon, page_header
from .navigation import NAV_LINKS

# description of the pages with a card, in the order of the navigation bar
PAGE_DESCRIPTIONS = {
    "/tabellen": "Anlagen nach Energieträger und Bundesland filtern und sortieren, die Ergebnisse herunterladen.",
    "/karten": (
        "Standorte der Anlagen eines Energieträgers in einem Bundesland oder in ganz Deutschland; "
        "ein Klick auf eine Anlage zeigt ihre wichtigsten Daten."
    ),
    "/download": (
        "Komplette Datenauszüge aller zwölf Energieträger als CSV oder Parquet, kleinere auch als Excel, "
        "und ein vollständiger Datenbank-Auszug mit allen Tabellen."
    ),
    "/tile-server": "Kartenkacheln (Mapbox Vector Tiles) der Anlagen für QGIS, MapLibre, OpenLayers und Leaflet.",
}


def page_card(path: str, title: str, name: str, description: str) -> dbc.Col:
    """Card linking to a page; the link covers the whole card."""
    return dbc.Col(
        dbc.Card(
            dbc.CardBody(
                [
                    html.Div(icon(name), className="start-card-icon"),
                    html.H2(dcc.Link(title, href=path, className="stretched-link"), className="h5"),
                    html.P(description, className="text-body-secondary mb-0"),
                ]
            ),
            className="start-card h-100",
        ),
        xs=12,
        sm=6,
        xl=3,
    )


start_div = dbc.Container(
    [
        page_header(
            "MaStR-App",
            [
                "Daten des ",
                html.Strong("Marktstammdatenregisters"),
                (
                    " (MaStR) der Bundesnetzagentur durchsuchen, auf Karten ansehen und in alternativen Formaten "
                    "herunterladen."
                ),
            ],
        ),
        dbc.Row(
            [
                page_card(path, label, name, PAGE_DESCRIPTIONS[path])
                for _, path, label, name in NAV_LINKS
                if path in PAGE_DESCRIPTIONS
            ],
            className="g-3 mb-4",
        ),
        html.P(
            [
                "Die Daten stammen aus dem öffentlich zugänglichen ",
                html.A(
                    "Gesamtdatenauszug des Marktstammdatenregisters",
                    href="https://www.marktstammdatenregister.de/MaStR/Datendownload",
                    target="_blank",
                    rel="noopener noreferrer",
                ),
                ". ",
                html.Span(id="start-data-status"),
            ]
        ),
        html.P(
            [
                (
                    "Die wichtigsten Begriffe des Marktstammdatenregisters und die Zusammenhänge zwischen den "
                    "Tabellen der Datenbank erklärt das "
                ),
                dcc.Link("Glossar", href="/glossar"),
                ".",
            ]
        ),
    ],
    fluid=True,
    className="start-page",
)

clientside_callback(
    """(description) => (description ? `Datenstand: ${description}.` : "")""",
    Output("start-data-status", "children"),
    Input("data-status-store", "data"),
)

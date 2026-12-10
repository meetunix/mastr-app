from pathlib import Path

import dash_bootstrap_components as dbc
from dash import Input, Output, callback, dcc, html

from .layout import page_header

glossar_div = dbc.Container(
    id="div-glossar",
    fluid=True,
    className="text-page",
    children=[
        page_header("Glossar"),
        html.Div(
            dcc.Markdown(id="md-glossar"),
            className="table-responsive",
        ),
    ],
)


@callback(Output("md-glossar", "children"), Input("url", "pathname"))
def refresh_glossar(pathname):
    try:
        return Path("assets/glossar.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(e)
        return "NA"

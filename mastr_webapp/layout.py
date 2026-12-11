"""Building blocks shared by the pages: icons, the page header, labelled
fields and the filter bar above tables and maps."""

import dash_bootstrap_components as dbc
from dash import html


def icon(name: str) -> html.I:
    """Icon of assets/icons.css. Decorative: hidden from screen readers, the
    text next to it says what it means."""
    return html.I(className=f"bi bi-{name}", **{"aria-hidden": "true"})


def page_header(title: str, lead: str | list | None = None) -> html.Header:
    """Title of a page, with an optional sentence about it."""
    return html.Header(
        [html.H1(title, className="page-title"), *([html.P(lead, className="page-lead")] if lead else [])],
        className="page-header",
    )


def field(label: str, control, title: str | None = None) -> html.Div:
    """A labelled dropdown. A click on the label opens the dropdown (its id
    is on its button). The button is named by its value (aria-labelledby of
    dcc.Dropdown), so screen readers get the label from the group around
    both. The title explains the field on mouse over."""
    label_id = f"{control.id}-label"
    return html.Div(
        [
            html.Label(label, id=label_id, htmlFor=control.id, title=title, className="form-label field-label"),
            control,
        ],
        role="group",
        **{"aria-labelledby": label_id},
    )


def filter_field(label: str, control, title: str | None = None) -> dbc.Col:
    """A field of a filter bar, as wide on all pages."""
    return dbc.Col(field(label, control, title), xs=12, sm=6, lg=4, xxl=3)


def filter_bar(*fields: dbc.Col) -> dbc.Row:
    return dbc.Row(list(fields), className="filter-bar g-3 mb-3")

"""Shared chart styling for the local and browser versions of the study."""

import base64
from collections.abc import Iterable
from pathlib import Path

import plotly.graph_objects as go

# Black, one red for what matters, then grey.
COLORS = ("#111111", "#d62828", "#6b7280", "#b8bcc4", "#7a1414")
STRIP = Path(__file__).resolve().parent.parent / "assets" / "header.jpg"
TEMPLATE = go.layout.Template(
    layout=go.Layout(
        colorway=COLORS,
        font=dict(color="#111111", size=14),
        paper_bgcolor="white",
        plot_bgcolor="white",
        title=dict(x=0, xanchor="left", font=dict(size=18), automargin=True),
        legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom"),
        margin=dict(l=20, r=20, b=20, t=90),
        height=390,
        xaxis=dict(showgrid=False, zeroline=False, automargin=True),
        yaxis=dict(gridcolor="#e8e8e8", showgrid=True, zerolinecolor="#b8bcc4", automargin=True),
    )
)


def with_gaps(
    years: Iterable[int], values: Iterable[float], missing: Iterable[int]
) -> tuple[list[int], list[float | None]]:
    """A year series with an empty point at each left-out year, so that its line breaks there."""
    points = dict(zip(years, values, strict=True))
    first, last = min(points), max(points)
    points |= {year: None for year in missing if first < year < last}
    ordered = sorted(points)
    return ordered, [points[year] for year in ordered]


def chart(
    figure: go.Figure,
    title: str,
    x_title: str,
    y_title: str,
    hover: str,
    *,
    years: bool = False,
) -> go.Figure:
    """Apply the study template and align year-series comparisons on hover."""
    figure.update_layout(
        template=TEMPLATE,
        title_text=title,
        xaxis_title=x_title,
        yaxis_title=y_title,
        hovermode="x unified" if years else "closest",
    )
    if years:
        figure.update_xaxes(tickformat="d", hoverformat="d")
    figure.update_traces(hovertemplate=hover + "<extra></extra>")
    return figure


def line_chart(
    series: dict[str, tuple],
    title: str,
    x_title: str,
    y_title: str,
    hover: str,
    *,
    years: bool = False,
) -> go.Figure:
    """Draw named lines in the same order as the legend."""
    figure = go.Figure()
    for name, (x, y) in series.items():
        figure.add_trace(go.Scatter(x=list(x), y=list(y), mode="lines", name=name))
    return chart(figure, title, x_title, y_title, hover, years=years)


def header(title: str, sentence: str) -> None:
    """The page title, one plain sentence and a thin strip drawn from the project's own data."""
    import streamlit as st  # only the app needs it; the pipeline also imports this module

    st.title(title)
    st.write(sentence)
    if STRIP.is_file():
        data = base64.b64encode(STRIP.read_bytes()).decode("ascii")
        st.html(
            f'<img src="data:image/jpeg;base64,{data}" alt="" width="1600" height="200" '
            'style="display:block;width:100%;height:auto">'
        )

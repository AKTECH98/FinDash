"""Stable color assignment for report-type charts."""

from __future__ import annotations

import plotly.express as px
import pandas as pd

_PALETTE = list(px.colors.qualitative.Set2)


def report_no_color_map(*frames: pd.DataFrame) -> dict[str, str]:
    """Map each report_no to a stable hex color across charts."""
    report_nos: set[str] = set()
    for frame in frames:
        if frame is None or frame.empty or "report_no" not in frame.columns:
            continue
        report_nos.update(str(value) for value in frame["report_no"].astype(str).tolist())

    ordered = sorted(report_nos, key=str.lower)
    if not ordered:
        return {}
    return {
        report_no: _PALETTE[index % len(_PALETTE)]
        for index, report_no in enumerate(ordered)
    }

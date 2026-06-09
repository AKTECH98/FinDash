"""Date-range coverage gap analysis for broker reports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

COVERAGE_EPOCH = datetime(1990, 1, 1)
GAP_STATUS_AVAILABLE = "available_not_ingested"
GAP_STATUS_NO_CATALOG = "no_catalog_file"

GapStatus = Literal["available_not_ingested", "no_catalog_file"]
SegmentLayer = Literal["ingested", "catalog_only"]

_GAP_STATUS_LABELS = {
    GAP_STATUS_AVAILABLE: "File available, not ingested",
    GAP_STATUS_NO_CATALOG: "No file in catalog",
}


@dataclass(frozen=True)
class CoverageGap:
    start: datetime
    end: datetime
    days: int
    status: GapStatus

    @property
    def status_label(self) -> str:
        return _GAP_STATUS_LABELS[self.status]


@dataclass(frozen=True)
class CoverageSegment:
    start: datetime
    end: datetime
    layer: SegmentLayer


def coverage_window_end() -> datetime:
    return datetime.combine(date.today(), datetime.min.time())


def merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    if not intervals:
        return []

    sorted_intervals = sorted(intervals, key=lambda item: item[0])
    merged: list[tuple[datetime, datetime]] = [sorted_intervals[0]]

    for start, end in sorted_intervals[1:]:
        last_start, last_end = merged[-1]
        if start <= last_end + timedelta(days=1):
            merged[-1] = (last_start, max(last_end, end))
        else:
            merged.append((start, end))

    return merged


def _clip_interval(
    start: datetime,
    end: datetime,
    window_start: datetime,
    window_end: datetime,
) -> tuple[datetime, datetime] | None:
    clipped_start = max(start, window_start)
    clipped_end = min(end, window_end)
    if clipped_end < clipped_start:
        return None
    return clipped_start, clipped_end


def find_gaps(
    covered: list[tuple[datetime, datetime]],
    window_start: datetime,
    window_end: datetime,
) -> list[tuple[datetime, datetime]]:
    merged = merge_intervals(covered)
    gaps: list[tuple[datetime, datetime]] = []
    cursor = window_start

    for start, end in merged:
        clipped = _clip_interval(start, end, window_start, window_end)
        if clipped is None:
            continue
        clipped_start, clipped_end = clipped
        if clipped_start > cursor:
            gap_end = min(clipped_start - timedelta(days=1), window_end)
            if gap_end >= cursor:
                gaps.append((cursor, gap_end))
        cursor = max(cursor, clipped_end + timedelta(days=1))

    if cursor <= window_end:
        gaps.append((cursor, window_end))

    return gaps


def intervals_overlap(
    left: tuple[datetime, datetime],
    right: tuple[datetime, datetime],
) -> bool:
    return left[0] <= right[1] and right[0] <= left[1]


def gap_overlaps_catalog(
    gap: tuple[datetime, datetime],
    catalog_intervals: list[tuple[datetime, datetime]],
) -> bool:
    return any(intervals_overlap(gap, catalog) for catalog in catalog_intervals)


def subtract_intervals(
    covered: list[tuple[datetime, datetime]],
    source: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    if not source:
        return []

    merged_covered = merge_intervals(covered)
    remaining: list[tuple[datetime, datetime]] = []

    for start, end in merge_intervals(source):
        cursor = start
        for cov_start, cov_end in merged_covered:
            if cov_end < cursor:
                continue
            if cov_start > end:
                break
            if cov_start > cursor:
                remaining.append((cursor, min(cov_start - timedelta(days=1), end)))
            cursor = max(cursor, cov_end + timedelta(days=1))
            if cursor > end:
                break
        if cursor <= end:
            remaining.append((cursor, end))

    return merge_intervals(remaining)


def covered_days(
    intervals: list[tuple[datetime, datetime]],
    window_start: datetime,
    window_end: datetime,
) -> int:
    total = 0
    for start, end in merge_intervals(intervals):
        clipped = _clip_interval(start, end, window_start, window_end)
        if clipped is None:
            continue
        clipped_start, clipped_end = clipped
        total += (clipped_end - clipped_start).days + 1
    return total


def window_days(window_start: datetime, window_end: datetime) -> int:
    return (window_end - window_start).days + 1


def classify_gaps(
    gaps: list[tuple[datetime, datetime]],
    catalog_intervals: list[tuple[datetime, datetime]],
) -> list[CoverageGap]:
    classified: list[CoverageGap] = []
    for start, end in gaps:
        status: GapStatus = (
            GAP_STATUS_AVAILABLE
            if gap_overlaps_catalog((start, end), catalog_intervals)
            else GAP_STATUS_NO_CATALOG
        )
        classified.append(
            CoverageGap(
                start=start,
                end=end,
                days=(end - start).days + 1,
                status=status,
            )
        )
    return classified


def build_coverage_segments(
    ingested_merged: list[tuple[datetime, datetime]],
    catalog_merged: list[tuple[datetime, datetime]],
) -> list[CoverageSegment]:
    segments: list[CoverageSegment] = [
        CoverageSegment(start=start, end=end, layer="ingested")
        for start, end in ingested_merged
    ]
    catalog_only = subtract_intervals(ingested_merged, catalog_merged)
    segments.extend(
        CoverageSegment(start=start, end=end, layer="catalog_only")
        for start, end in catalog_only
    )
    segments.sort(key=lambda segment: (segment.start, segment.layer))
    return segments

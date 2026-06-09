"""
ingestion_plan.py — Per-ARN two-stage ingest plan (bootstrap vs update).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from backend.broker_code import is_valid_broker_code
from backend.etl.etl_config import (
    CAMS_STAGE1_ORDER,
    CAMS_STAGE_REPORTS,
    KFINTECH_STAGE1_ORDER,
    KFINTECH_STAGE1_REPORTS,
    KFINTECH_STAGE2_REPORTS,
)
from backend.etl.file_catalog import FileRecord

logger = logging.getLogger(__name__)


@dataclass
class PlannedFile:
    record: FileRecord
    ingest_phase: str
    report_no: str


@dataclass
class ArnPlanSummary:
    registrar: str
    broker_code: str
    stage: str  # bootstrap | update
    gate_ok: bool = True
    missing_reports: list[str] = field(default_factory=list)
    stage1_files: int = 0
    stage2_files: int = 0


def planning_report_no(rec: FileRecord) -> str:
    """Report type for stage routing — metadata first, then parser/filename."""
    rn = (rec.report_no or "").strip()
    if rn == "WBR4":
        return "WBR9"
    if rn and rn != "UNKNOWN":
        return rn
    if rec.registrar == "KFINTECH":
        pt = rec.parser_type or ""
        if pt in KFINTECH_STAGE1_REPORTS or pt in KFINTECH_STAGE2_REPORTS:
            return pt
        name = rec.filename.upper()
        for prefix in (
            "MFSD201", "MFSD203", "MFSD211", "MFSD243",
            "MFSD307", "MFSD310", "MFSD311", "MFSD313",
        ):
            if name.startswith(prefix):
                return prefix
        if pt == "MFSD203":
            return "MFSD203"
        if pt == "MFSD211":
            return "MFSD211"
    if rec.registrar == "CAMS" and rec.parser_type:
        from backend.etl.etl_config import CAMS_PARSER_TO_REPORT_NO

        return CAMS_PARSER_TO_REPORT_NO.get(rec.parser_type, rec.parser_type)
    return rn or "UNKNOWN"


def _sort_key(rec: FileRecord) -> tuple:
    return (rec.sort_date or "9999-12-31", rec.from_date or "", rec.filename)


def _latest_file(files: list[FileRecord]) -> FileRecord | None:
    if not files:
        return None
    return max(files, key=lambda f: (f.sort_date or "", f.to_date or "", f.filename))


def _longest_duration_file(files: list[FileRecord]) -> FileRecord | None:
    if not files:
        return None
    with_duration = [f for f in files if f.duration_days is not None]
    if with_duration:
        return max(
            with_duration,
            key=lambda f: (f.duration_days or 0, f.to_date or "", f.sort_date or ""),
        )
    return max(files, key=lambda f: (f.sort_date or "", f.to_date or ""))


def _group_by_arn(
    records: list[FileRecord],
    registrar: str,
) -> dict[str, list[FileRecord]]:
    groups: dict[str, list[FileRecord]] = {}
    for rec in records:
        if rec.registrar != registrar:
            continue
        arn = rec.broker_code
        if not is_valid_broker_code(arn):
            logger.warning(
                "Skipping %s — no sniffed ARN (%s)",
                rec.filename,
                rec.report_no,
            )
            continue
        groups.setdefault(arn, []).append(rec)
    return groups


def _stage1_gate(
    files: list[FileRecord],
    required: frozenset[str],
) -> tuple[bool, list[str]]:
    present = {planning_report_no(f) for f in files}
    missing = sorted(required - present)
    return len(missing) == 0, missing


def _plan_stage1_kfintech(
    arn: str,
    files: list[FileRecord],
    ingested: set[tuple[str, str, str]],
) -> tuple[list[PlannedFile], ArnPlanSummary]:
    gate_ok, missing = _stage1_gate(files, KFINTECH_STAGE1_REPORTS)
    summary = ArnPlanSummary(
        registrar="KFINTECH",
        broker_code=arn,
        stage="bootstrap",
        gate_ok=gate_ok,
        missing_reports=missing,
    )
    plan: list[PlannedFile] = []
    by_report: dict[str, list[FileRecord]] = {}
    for f in files:
        pr = planning_report_no(f)
        if pr in KFINTECH_STAGE1_REPORTS:
            by_report.setdefault(pr, []).append(f)

    for report_no in KFINTECH_STAGE1_ORDER:
        group = by_report.get(report_no, [])
        latest = _latest_file(group)
        if latest and latest.ingest_key() not in ingested:
            plan.append(PlannedFile(latest, "stage1_bootstrap", report_no))
            summary.stage1_files += 1

    return plan, summary


def _plan_stage2_kfintech(
    arn: str,
    files: list[FileRecord],
    ingested: set[tuple[str, str, str]],
) -> tuple[list[PlannedFile], ArnPlanSummary]:
    summary = ArnPlanSummary(
        registrar="KFINTECH",
        broker_code=arn,
        stage="update",
        gate_ok=True,
    )
    plan: list[PlannedFile] = []
    pending = [
        f
        for f in files
        if planning_report_no(f) in KFINTECH_STAGE2_REPORTS
        and f.ingest_key() not in ingested
    ]
    for rec in sorted(pending, key=_sort_key):
        plan.append(
            PlannedFile(rec, "stage2_update", planning_report_no(rec))
        )
        summary.stage2_files += 1
    return plan, summary


def _plan_stage1_cams(
    arn: str,
    files: list[FileRecord],
    ingested: set[tuple[str, str, str]],
) -> tuple[list[PlannedFile], ArnPlanSummary]:
    gate_ok, missing = _stage1_gate(files, CAMS_STAGE_REPORTS)
    summary = ArnPlanSummary(
        registrar="CAMS",
        broker_code=arn,
        stage="bootstrap",
        gate_ok=gate_ok,
        missing_reports=missing,
    )
    plan: list[PlannedFile] = []
    by_report: dict[str, list[FileRecord]] = {}
    for f in files:
        pr = planning_report_no(f)
        if pr in CAMS_STAGE_REPORTS:
            by_report.setdefault(pr, []).append(f)

    for report_no in CAMS_STAGE1_ORDER:
        group = by_report.get(report_no, [])
        baseline = _longest_duration_file(group)
        if baseline and baseline.ingest_key() not in ingested:
            plan.append(PlannedFile(baseline, "stage1_bootstrap", report_no))
            summary.stage1_files += 1

    return plan, summary


def _plan_stage2_cams(
    arn: str,
    files: list[FileRecord],
    ingested: set[tuple[str, str, str]],
) -> tuple[list[PlannedFile], ArnPlanSummary]:
    summary = ArnPlanSummary(
        registrar="CAMS",
        broker_code=arn,
        stage="update",
        gate_ok=True,
    )
    plan: list[PlannedFile] = []
    pending = [
        f
        for f in files
        if planning_report_no(f) in CAMS_STAGE_REPORTS
        and f.ingest_key() not in ingested
    ]
    for rec in sorted(pending, key=_sort_key):
        plan.append(
            PlannedFile(rec, "stage2_update", planning_report_no(rec))
        )
        summary.stage2_files += 1
    return plan, summary


def build_ingestion_plan(
    records: list[FileRecord],
    ingested: set[tuple[str, str, str]],
    *,
    registrar_filter: str | None = None,
    known_arns: dict[str, set[str]] | None = None,
) -> list[PlannedFile]:
    """Build ordered plan: all stage-1 bootstrap, then stage-2 updates."""
    known = known_arns or {"CAMS": set(), "KFINTECH": set()}
    stage1_plan: list[PlannedFile] = []
    stage2_plan: list[PlannedFile] = []

    registrars: list[str] = []
    if registrar_filter in (None, "", "ALL"):
        registrars = ["CAMS", "KFINTECH"]
    else:
        registrars = [registrar_filter.upper()]

    for registrar in registrars:
        groups = _group_by_arn(records, registrar)
        known_set = known.get(registrar, set())

        for arn, files in sorted(groups.items()):
            is_known = arn in known_set

            if not is_known:
                if registrar == "KFINTECH":
                    s1, summary = _plan_stage1_kfintech(arn, files, ingested)
                else:
                    s1, summary = _plan_stage1_cams(arn, files, ingested)
                stage1_plan.extend(s1)
                if summary.gate_ok:
                    if registrar == "KFINTECH":
                        s2, summary2 = _plan_stage2_kfintech(arn, files, ingested)
                    else:
                        s2, summary2 = _plan_stage2_cams(arn, files, ingested)
                    stage2_plan.extend(s2)
                    summary.stage2_files = summary2.stage2_files
                else:
                    logger.warning(
                        "%s bootstrap %s — gate failed, missing %s; stage 2 skipped",
                        registrar,
                        arn,
                        ", ".join(summary.missing_reports),
                    )
            else:
                if registrar == "KFINTECH":
                    s2, _summary = _plan_stage2_kfintech(arn, files, ingested)
                else:
                    s2, _summary = _plan_stage2_cams(arn, files, ingested)
                stage2_plan.extend(s2)

    return stage1_plan + stage2_plan


def build_plan_summaries(
    records: list[FileRecord],
    ingested: set[tuple[str, str, str]],
    *,
    registrar_filter: str | None = None,
    known_arns: dict[str, set[str]] | None = None,
) -> list[ArnPlanSummary]:
    """Return per-ARN summaries for logging (mirrors build_ingestion_plan logic)."""
    known = known_arns or {"CAMS": set(), "KFINTECH": set()}
    summaries: list[ArnPlanSummary] = []

    registrars: list[str] = []
    if registrar_filter in (None, "", "ALL"):
        registrars = ["CAMS", "KFINTECH"]
    else:
        registrars = [registrar_filter.upper()]

    for registrar in registrars:
        groups = _group_by_arn(records, registrar)
        known_set = known.get(registrar, set())
        for arn, files in sorted(groups.items()):
            if arn not in known_set:
                if registrar == "KFINTECH":
                    _, summary = _plan_stage1_kfintech(arn, files, ingested)
                    if summary.gate_ok:
                        _, s2 = _plan_stage2_kfintech(arn, files, ingested)
                        summary.stage2_files = s2.stage2_files
                else:
                    _, summary = _plan_stage1_cams(arn, files, ingested)
                    if summary.gate_ok:
                        _, s2 = _plan_stage2_cams(arn, files, ingested)
                        summary.stage2_files = s2.stage2_files
            else:
                if registrar == "KFINTECH":
                    _, summary = _plan_stage2_kfintech(arn, files, ingested)
                else:
                    _, summary = _plan_stage2_cams(arn, files, ingested)
            summaries.append(summary)
    return summaries


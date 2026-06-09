"""Upsert investors, folios, joint holders, and nominees."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from services.ingestion.warehouse.connection import utc_now_iso
from services.ingestion.warehouse.investor_uid import derive_investor_uid


@dataclass
class InvestorData:
    investor_uid: str
    investor_name: str | None = None
    pan_no: str | None = None
    guard_pan: str | None = None
    inv_dob: str | None = None
    email: str | None = None
    inv_mob_no: str | None = None
    phone_office: str | None = None
    phone_residence: str | None = None
    inv_occupation: str | None = None
    tax_status: str | None = None
    address1: str | None = None
    address2: str | None = None
    address3: str | None = None
    city: str | None = None
    pincode: str | None = None


@dataclass
class FolioData:
    folio_no: str
    investor: InvestorData
    bank_name: str | None = None
    bank_branch: str | None = None
    account_type: str | None = None
    account_no: str | None = None
    bank_add1: str | None = None
    bank_add2: str | None = None
    bank_add3: str | None = None
    bank_city: str | None = None
    bank_pincode: str | None = None


@dataclass
class FolioSchemeData:
    folio_no: str
    prod_code: str
    broker_code: str | None = None
    report_date: str | None = None


@dataclass
class JointHolderData:
    folio_no: str
    slot: int
    joint_holder_name: str | None = None
    joint_pan: str | None = None


@dataclass
class NomineeData:
    folio_no: str
    slot: int
    nom_name: str | None = None
    nom_relation: str | None = None
    nom_addr1: str | None = None
    nom_addr2: str | None = None
    nom_addr3: str | None = None
    nom_city: str | None = None
    nom_state: str | None = None
    nom_pincode: str | None = None
    nom_ph_off: str | None = None
    nom_ph_res: str | None = None
    nom_email: str | None = None
    nom_percentage: float | None = None


@dataclass
class InvestorLoadResult:
    rows_read: int = 0
    rows_inserted: int = 0
    rows_updated: int = 0
    rows_skipped: int = 0
    conflicts: int = 0
    errors: int = 0


INVESTOR_FIELDS = (
    "investor_name",
    "pan_no",
    "guard_pan",
    "inv_dob",
    "email",
    "inv_mob_no",
    "phone_office",
    "phone_residence",
    "inv_occupation",
    "tax_status",
    "address1",
    "address2",
    "address3",
    "city",
    "pincode",
)


def _report_date_key(value: str | None) -> str:
    return value or ""


def _is_newer(incoming: str | None, existing: str | None) -> bool:
    return _report_date_key(incoming) >= _report_date_key(existing)


def _row_get(row: sqlite3.Row | None, field: str) -> Any:
    if row is None:
        return None
    return row[field]


def upsert_investor_bundle(
    conn: sqlite3.Connection,
    *,
    registrar: str,
    source_message_id: str,
    report_date: str | None,
    broker_code: str | None,
    folios: dict[str, FolioData],
    folio_schemes: list[FolioSchemeData],
    joint_holders: list[JointHolderData],
    nominees: list[NomineeData],
    strict_fk: bool = False,
) -> InvestorLoadResult:
    result = InvestorLoadResult(rows_read=len(folio_schemes))
    ts = utc_now_iso()

    with conn:
        for folio in folios.values():
            uid = folio.investor.investor_uid
            if not uid:
                result.rows_skipped += 1
                continue

            existing_inv = conn.execute(
                "SELECT * FROM investors WHERE investor_uid = ?", (uid,)
            ).fetchone()

            if existing_inv is None:
                conn.execute(
                    """
                    INSERT INTO investors (
                        investor_uid, investor_name, pan_no, guard_pan, inv_dob,
                        email, inv_mob_no, phone_office, phone_residence,
                        inv_occupation, tax_status, address1, address2, address3,
                        city, pincode, last_report_date, last_source_message_id,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        uid,
                        folio.investor.investor_name,
                        folio.investor.pan_no,
                        folio.investor.guard_pan,
                        folio.investor.inv_dob,
                        folio.investor.email,
                        folio.investor.inv_mob_no,
                        folio.investor.phone_office,
                        folio.investor.phone_residence,
                        folio.investor.inv_occupation,
                        folio.investor.tax_status,
                        folio.investor.address1,
                        folio.investor.address2,
                        folio.investor.address3,
                        folio.investor.city,
                        folio.investor.pincode,
                        report_date,
                        source_message_id,
                        ts,
                        ts,
                    ),
                )
                result.rows_inserted += 1
            elif _is_newer(report_date, existing_inv["last_report_date"]):
                for field in INVESTOR_FIELDS:
                    existing_val = existing_inv[field]
                    incoming_val = getattr(folio.investor, field)
                    if existing_val != incoming_val and incoming_val is not None:
                        conn.execute(
                            """
                            INSERT INTO investor_field_conflicts (
                                investor_uid, field_name, existing_value, incoming_value,
                                existing_report_date, incoming_report_date, winner,
                                broker_code, registrar, source_message_id
                            ) VALUES (?, ?, ?, ?, ?, ?, 'incoming', ?, ?, ?)
                            """,
                            (
                                uid,
                                field,
                                existing_val,
                                incoming_val,
                                existing_inv["last_report_date"],
                                report_date,
                                broker_code,
                                registrar,
                                source_message_id,
                            ),
                        )
                        result.conflicts += 1

                conn.execute(
                    """
                    UPDATE investors SET
                        investor_name = ?, pan_no = ?, guard_pan = ?, inv_dob = ?,
                        email = ?, inv_mob_no = ?, phone_office = ?, phone_residence = ?,
                        inv_occupation = ?, tax_status = ?, address1 = ?, address2 = ?,
                        address3 = ?, city = ?, pincode = ?,
                        last_report_date = ?, last_source_message_id = ?, updated_at = ?
                    WHERE investor_uid = ?
                    """,
                    (
                        folio.investor.investor_name,
                        folio.investor.pan_no,
                        folio.investor.guard_pan,
                        folio.investor.inv_dob,
                        folio.investor.email,
                        folio.investor.inv_mob_no,
                        folio.investor.phone_office,
                        folio.investor.phone_residence,
                        folio.investor.inv_occupation,
                        folio.investor.tax_status,
                        folio.investor.address1,
                        folio.investor.address2,
                        folio.investor.address3,
                        folio.investor.city,
                        folio.investor.pincode,
                        report_date,
                        source_message_id,
                        ts,
                        uid,
                    ),
                )
                result.rows_updated += 1
            else:
                result.rows_skipped += 1

            existing_folio = conn.execute(
                "SELECT * FROM folios WHERE registrar = ? AND folio_no = ?",
                (registrar, folio.folio_no),
            ).fetchone()

            if existing_folio is None:
                conn.execute(
                    """
                    INSERT INTO folios (
                        registrar, folio_no, investor_uid, bank_name, bank_branch,
                        account_type, account_no, bank_add1, bank_add2, bank_add3,
                        bank_city, bank_pincode, last_report_date, last_source_message_id,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        registrar,
                        folio.folio_no,
                        uid,
                        folio.bank_name,
                        folio.bank_branch,
                        folio.account_type,
                        folio.account_no,
                        folio.bank_add1,
                        folio.bank_add2,
                        folio.bank_add3,
                        folio.bank_city,
                        folio.bank_pincode,
                        report_date,
                        source_message_id,
                        ts,
                        ts,
                    ),
                )
                result.rows_inserted += 1
            elif _is_newer(report_date, existing_folio["last_report_date"]):
                conn.execute(
                    """
                    UPDATE folios SET
                        investor_uid = ?, bank_name = ?, bank_branch = ?,
                        account_type = ?, account_no = ?, bank_add1 = ?, bank_add2 = ?,
                        bank_add3 = ?, bank_city = ?, bank_pincode = ?,
                        last_report_date = ?, last_source_message_id = ?, updated_at = ?
                    WHERE registrar = ? AND folio_no = ?
                    """,
                    (
                        uid,
                        folio.bank_name,
                        folio.bank_branch,
                        folio.account_type,
                        folio.account_no,
                        folio.bank_add1,
                        folio.bank_add2,
                        folio.bank_add3,
                        folio.bank_city,
                        folio.bank_pincode,
                        report_date,
                        source_message_id,
                        ts,
                        registrar,
                        folio.folio_no,
                    ),
                )
                result.rows_updated += 1

        for jh in joint_holders:
            if jh.folio_no not in folios:
                continue
            conn.execute(
                """
                INSERT INTO joint_holders (
                    registrar, folio_no, slot, joint_holder_name, joint_pan,
                    last_source_message_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(registrar, folio_no, slot) DO UPDATE SET
                    joint_holder_name = excluded.joint_holder_name,
                    joint_pan = excluded.joint_pan,
                    last_source_message_id = excluded.last_source_message_id,
                    updated_at = excluded.updated_at
                """,
                (
                    registrar,
                    jh.folio_no,
                    jh.slot,
                    jh.joint_holder_name,
                    jh.joint_pan,
                    source_message_id,
                    ts,
                    ts,
                ),
            )

        for nom in nominees:
            if nom.folio_no not in folios:
                continue
            conn.execute(
                """
                INSERT INTO nominees (
                    registrar, folio_no, slot, nom_name, nom_relation,
                    nom_addr1, nom_addr2, nom_addr3, nom_city, nom_state,
                    nom_pincode, nom_ph_off, nom_ph_res, nom_email, nom_percentage,
                    last_source_message_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(registrar, folio_no, slot) DO UPDATE SET
                    nom_name = excluded.nom_name,
                    nom_relation = excluded.nom_relation,
                    nom_addr1 = excluded.nom_addr1,
                    nom_addr2 = excluded.nom_addr2,
                    nom_addr3 = excluded.nom_addr3,
                    nom_city = excluded.nom_city,
                    nom_state = excluded.nom_state,
                    nom_pincode = excluded.nom_pincode,
                    nom_ph_off = excluded.nom_ph_off,
                    nom_ph_res = excluded.nom_ph_res,
                    nom_email = excluded.nom_email,
                    nom_percentage = excluded.nom_percentage,
                    last_source_message_id = excluded.last_source_message_id,
                    updated_at = excluded.updated_at
                """,
                (
                    registrar,
                    nom.folio_no,
                    nom.slot,
                    nom.nom_name,
                    nom.nom_relation,
                    nom.nom_addr1,
                    nom.nom_addr2,
                    nom.nom_addr3,
                    nom.nom_city,
                    nom.nom_state,
                    nom.nom_pincode,
                    nom.nom_ph_off,
                    nom.nom_ph_res,
                    nom.nom_email,
                    nom.nom_percentage,
                    source_message_id,
                    ts,
                    ts,
                ),
            )

        for fs in folio_schemes:
            scheme_exists = conn.execute(
                "SELECT 1 FROM schemes WHERE registrar = ? AND prod_code = ?",
                (registrar, fs.prod_code),
            ).fetchone()
            if scheme_exists is None:
                result.errors += 1
                if strict_fk:
                    raise ValueError(f"Unknown prod_code: {fs.prod_code}")
                continue

            folio_exists = conn.execute(
                "SELECT 1 FROM folios WHERE registrar = ? AND folio_no = ?",
                (registrar, fs.folio_no),
            ).fetchone()
            if folio_exists is None:
                result.errors += 1
                continue

            existing_fs = conn.execute(
                """
                SELECT report_date FROM folio_schemes
                WHERE registrar = ? AND folio_no = ? AND prod_code = ?
                """,
                (registrar, fs.folio_no, fs.prod_code),
            ).fetchone()

            if existing_fs is None:
                conn.execute(
                    """
                    INSERT INTO folio_schemes (
                        registrar, folio_no, prod_code, broker_code, report_date,
                        last_source_message_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        registrar,
                        fs.folio_no,
                        fs.prod_code,
                        fs.broker_code,
                        fs.report_date or report_date,
                        source_message_id,
                        ts,
                        ts,
                    ),
                )
                result.rows_inserted += 1
            elif _is_newer(fs.report_date or report_date, existing_fs["report_date"]):
                conn.execute(
                    """
                    UPDATE folio_schemes SET
                        broker_code = ?, report_date = ?,
                        last_source_message_id = ?, updated_at = ?
                    WHERE registrar = ? AND folio_no = ? AND prod_code = ?
                    """,
                    (
                        fs.broker_code,
                        fs.report_date or report_date,
                        source_message_id,
                        ts,
                        registrar,
                        fs.folio_no,
                        fs.prod_code,
                    ),
                )
                result.rows_updated += 1
            else:
                result.rows_skipped += 1

    return result


def build_investor_from_row(
    *,
    investor_name: str | None,
    pan_no: str | None,
    guard_pan: str | None,
    inv_dob: str | None = None,
    email: str | None = None,
    inv_mob_no: str | None = None,
    phone_office: str | None = None,
    phone_residence: str | None = None,
    inv_occupation: str | None = None,
    tax_status: str | None = None,
    address1: str | None = None,
    address2: str | None = None,
    address3: str | None = None,
    city: str | None = None,
    pincode: str | None = None,
) -> InvestorData | None:
    uid = derive_investor_uid(
        pan_no=pan_no,
        guard_pan=guard_pan,
        investor_name=investor_name,
    )
    if uid is None:
        return None
    return InvestorData(
        investor_uid=uid,
        investor_name=investor_name or None,
        pan_no=pan_no or None,
        guard_pan=guard_pan or None,
        inv_dob=inv_dob or None,
        email=email or None,
        inv_mob_no=inv_mob_no or None,
        phone_office=phone_office or None,
        phone_residence=phone_residence or None,
        inv_occupation=inv_occupation or None,
        tax_status=tax_status or None,
        address1=address1 or None,
        address2=address2 or None,
        address3=address3 or None,
        city=city or None,
        pincode=pincode or None,
    )

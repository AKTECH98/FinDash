"""Load CAMS WBR9 investor master from DBF."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from services.ingestion.config import REGISTRAR_CAMS
from services.ingestion.loaders.io import read_dbf
from services.ingestion.utils.coerce import as_percentage, as_text
from services.ingestion.utils.dates import datetime_to_iso
from services.ingestion.warehouse.investor_store import (
    FolioData,
    FolioSchemeData,
    InvestorLoadResult,
    JointHolderData,
    NomineeData,
    build_investor_from_row,
    upsert_investor_bundle,
)


def map_wbr9_dataframe(df: pd.DataFrame) -> tuple[
    dict[str, FolioData],
    list[FolioSchemeData],
    list[JointHolderData],
    list[NomineeData],
    str | None,
]:
    folios: dict[str, FolioData] = {}
    folio_schemes: list[FolioSchemeData] = []
    joint_holders: list[JointHolderData] = []
    nominees: list[NomineeData] = []
    report_date: str | None = None

    for row in df.itertuples(index=False):
        row_dict = row._asdict()
        folio_no = as_text(row_dict.get("foliochk"))
        prod_code = as_text(row_dict.get("product"))
        if not folio_no or not prod_code:
            continue

        rep = datetime_to_iso(as_text(row_dict.get("rep_date")))
        if rep and (report_date is None or rep > report_date):
            report_date = rep

        if folio_no not in folios:
            investor = build_investor_from_row(
                investor_name=as_text(row_dict.get("inv_name")),
                pan_no=as_text(row_dict.get("pan_no")),
                guard_pan=as_text(row_dict.get("guard_pan")),
                inv_dob=datetime_to_iso(as_text(row_dict.get("inv_dob"))),
                email=as_text(row_dict.get("email")),
                inv_mob_no=as_text(row_dict.get("mobile_no")),
                phone_office=as_text(row_dict.get("phone_off")),
                phone_residence=as_text(row_dict.get("phone_res")),
                inv_occupation=as_text(row_dict.get("occupation")),
                tax_status=as_text(row_dict.get("tax_status")),
                address1=as_text(row_dict.get("address1")),
                address2=as_text(row_dict.get("address2")),
                address3=as_text(row_dict.get("address3")),
                city=as_text(row_dict.get("city")),
                pincode=as_text(row_dict.get("pincode")),
            )
            if investor is None:
                continue
            folios[folio_no] = FolioData(
                folio_no=folio_no,
                investor=investor,
                bank_name=as_text(row_dict.get("bank_name")),
                bank_branch=as_text(row_dict.get("branch")),
                account_type=as_text(row_dict.get("ac_type")),
                account_no=as_text(row_dict.get("ac_no")),
                bank_add1=as_text(row_dict.get("b_address1")),
                bank_add2=as_text(row_dict.get("b_address2")),
                bank_add3=as_text(row_dict.get("b_address3")),
                bank_city=as_text(row_dict.get("b_city")),
                bank_pincode=as_text(row_dict.get("b_pincode")),
            )

            for slot, name_col, pan_col in (
                (1, "jnt_name1", "joint1_pan"),
                (2, "jnt_name2", "joint2_pan"),
            ):
                name = as_text(row_dict.get(name_col))
                pan = as_text(row_dict.get(pan_col))
                if name or pan:
                    joint_holders.append(
                        JointHolderData(
                            folio_no=folio_no,
                            slot=slot,
                            joint_holder_name=name,
                            joint_pan=pan,
                        )
                    )

            nom_slots = (
                (
                    1,
                    "nom_name",
                    "relation",
                    "nom_addr1",
                    "nom_addr2",
                    "nom_addr3",
                    "nom_city",
                    "nom_state",
                    "nom_pincod",
                    "nom_ph_off",
                    "nom_ph_res",
                    "nom_email",
                    "nom_percen",
                ),
                (
                    2,
                    "nom2_name",
                    "nom2_relat",
                    "nom2_addr1",
                    "nom2_addr2",
                    "nom2_addr3",
                    "nom2_city",
                    "nom2_state",
                    "nom2_pinco",
                    "nom2_ph_of",
                    "nom2_ph_re",
                    "nom2_email",
                    "nom2_perce",
                ),
            )
            for slot, *cols in nom_slots:
                values = [as_text(row_dict.get(col)) for col in cols]
                if any(values):
                    nominees.append(
                        NomineeData(
                            folio_no=folio_no,
                            slot=slot,
                            nom_name=values[0],
                            nom_relation=values[1],
                            nom_addr1=values[2],
                            nom_addr2=values[3],
                            nom_addr3=values[4],
                            nom_city=values[5],
                            nom_state=values[6],
                            nom_pincode=values[7],
                            nom_ph_off=values[8],
                            nom_ph_res=values[9],
                            nom_email=values[10],
                            nom_percentage=as_percentage(values[11]),
                        )
                    )

        folio_schemes.append(
            FolioSchemeData(
                folio_no=folio_no,
                prod_code=prod_code,
                broker_code=as_text(row_dict.get("broker_cod")),
                report_date=datetime_to_iso(as_text(row_dict.get("rep_date"))),
            )
        )

    return folios, folio_schemes, joint_holders, nominees, report_date


def load_wbr9_into_warehouse(
    conn,
    dbf_path: Path,
    *,
    source_message_id: str,
    broker_code: str | None,
    strict_fk: bool = False,
) -> InvestorLoadResult:
    df = read_dbf(dbf_path)
    folios, folio_schemes, joint_holders, nominees, report_date = map_wbr9_dataframe(df)
    return upsert_investor_bundle(
        conn,
        registrar=REGISTRAR_CAMS,
        source_message_id=source_message_id,
        report_date=report_date,
        broker_code=broker_code,
        folios=folios,
        folio_schemes=folio_schemes,
        joint_holders=joint_holders,
        nominees=nominees,
        strict_fk=strict_fk,
    )

"""Load KFintech MFSD211/MFSD311 investor master from CSV."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from services.ingestion.config import REGISTRAR_KFINTECH
from services.ingestion.loaders.io import read_csv
from services.ingestion.utils.coerce import as_percentage, pick_col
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


def map_kfintech_investor_dataframe(df: pd.DataFrame) -> tuple[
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
        folio_no = pick_col(row_dict, "folio")
        prod_code = pick_col(row_dict, "product_code")
        if not folio_no or not prod_code:
            continue

        rep = datetime_to_iso(pick_col(row_dict, "report_date"))
        if rep and (report_date is None or rep > report_date):
            report_date = rep

        if folio_no not in folios:
            investor = build_investor_from_row(
                investor_name=pick_col(row_dict, "investor_name"),
                pan_no=pick_col(row_dict, "pan_number", "pan_no"),
                guard_pan=pick_col(row_dict, "guardpanno", "guard_pan"),
                inv_dob=datetime_to_iso(pick_col(row_dict, "date_of_birth")),
                email=pick_col(row_dict, "email"),
                inv_mob_no=pick_col(row_dict, "mobile_number"),
                phone_office=pick_col(row_dict, "phone_office"),
                phone_residence=pick_col(row_dict, "phone_residence"),
                inv_occupation=pick_col(row_dict, "occupation_description"),
                tax_status=pick_col(row_dict, "statusdesc", "status"),
                address1=pick_col(row_dict, "address_#1", "address1"),
                address2=pick_col(row_dict, "address_#2", "address2"),
                address3=pick_col(row_dict, "address_#3", "address3"),
                city=pick_col(row_dict, "city"),
                pincode=pick_col(row_dict, "pincode"),
            )
            if investor is None:
                continue
            folios[folio_no] = FolioData(
                folio_no=folio_no,
                investor=investor,
                bank_name=pick_col(row_dict, "bank_name"),
                bank_branch=pick_col(row_dict, "branch"),
                account_type=pick_col(row_dict, "account_type"),
                account_no=pick_col(row_dict, "bankaccno", "bank_acno"),
                bank_add1=pick_col(row_dict, "bank_address_#1"),
                bank_add2=pick_col(row_dict, "bank_address_#2"),
                bank_add3=pick_col(row_dict, "bank_address_#3"),
                bank_city=pick_col(row_dict, "bank_city"),
                bank_pincode=None,
            )

            for slot, name_col, pan_col in (
                (1, "joint_name_1", "pan2"),
                (2, "joint_name_2", "pan3"),
            ):
                name = pick_col(row_dict, name_col)
                pan = pick_col(row_dict, pan_col)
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
                    "nominee",
                    "nominee_relation",
                    "nominee_address1",
                    "nominee_address2",
                    "nominee_address3",
                    "nominee_city",
                    "nominee_state",
                    "nominee_pin_code",
                    None,
                    "nominee_phone_residence",
                    "nominee_email",
                    "nominee_ratio",
                ),
                (
                    2,
                    "nominee2",
                    "nominee2_relation",
                    "nominee2_address1",
                    "nominee2_address2",
                    "nominee2_address3",
                    "nominee2_city",
                    "nominee2_state",
                    "nominee2_pin_code",
                    None,
                    "nominee2_phone_residence",
                    "nominee2_email",
                    "nominee2_ratio",
                ),
            )
            for slot, *cols in nom_slots:
                values = [pick_col(row_dict, col) if col else None for col in cols]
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
                broker_code=pick_col(row_dict, "broker_code"),
                report_date=datetime_to_iso(pick_col(row_dict, "report_date")),
            )
        )

    return folios, folio_schemes, joint_holders, nominees, report_date


def load_kfintech_investor_into_warehouse(
    conn,
    csv_path: Path,
    *,
    source_message_id: str,
    broker_code: str | None,
    strict_fk: bool = False,
) -> InvestorLoadResult:
    df = read_csv(csv_path)
    folios, folio_schemes, joint_holders, nominees, report_date = map_kfintech_investor_dataframe(
        df
    )
    return upsert_investor_bundle(
        conn,
        registrar=REGISTRAR_KFINTECH,
        source_message_id=source_message_id,
        report_date=report_date,
        broker_code=broker_code,
        folios=folios,
        folio_schemes=folio_schemes,
        joint_holders=joint_holders,
        nominees=nominees,
        strict_fk=strict_fk,
    )

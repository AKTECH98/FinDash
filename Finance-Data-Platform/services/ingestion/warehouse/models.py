"""Warehouse row models for scheme master loads."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AmcRow:
    registrar: str
    amc_code: str
    amc_name: str


@dataclass(frozen=True)
class SchemeRow:
    registrar: str
    prod_code: str
    amc_code: str
    scheme_code: str
    scheme_name: str
    asset_class: str | None
    isin_no: str | None

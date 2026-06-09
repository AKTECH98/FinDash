"""Tests for client_uid resolution."""

from backend.etl.client_identity import resolve_client_uid


def test_valid_pan_with_different_guardian_uses_p_uid():
    uid, gpan, status = resolve_client_uid(
        pan="ABCDE1234F",
        guardian_pan="XYZAB5678C",
        investor_name="Test Investor",
    )
    assert uid == "P-ABCDE1234F"
    assert gpan == "XYZAB5678C"
    assert status == "ok"


def test_minor_tax_status_with_valid_pan_uses_p_uid():
    uid, gpan, status = resolve_client_uid(
        pan="ABCDE1234F",
        guardian_pan="XYZAB5678C",
        investor_name="Minor Child",
        tax_status="MINOR",
    )
    assert uid == "P-ABCDE1234F"
    assert gpan == "XYZAB5678C"
    assert status == "ok"


def test_guardian_only_uses_g_uid():
    uid, gpan, status = resolve_client_uid(
        pan="",
        guardian_pan="XYZAB5678C",
        investor_name="Minor Only",
        tax_status="MINOR",
    )
    assert uid == "G-XYZAB5678C-MINORONLY"
    assert gpan == "XYZAB5678C"
    assert status == "ok"


def test_no_valid_pan_uses_tmp_uid():
    uid, gpan, status = resolve_client_uid(
        pan="",
        guardian_pan="",
        investor_name="Unknown",
        registrar="KFINTECH",
        folio_no="12345",
        seq=7,
    )
    assert uid == "TMP-KFINTECH-12345"
    assert status == "needs_update"

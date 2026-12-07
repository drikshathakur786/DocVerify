"""Tests for rental domain normalization and rule validators."""

from __future__ import annotations

from docverify.core.schemas import FieldResult
from docverify.domains.rental.validators import normalize_rental_field, validate_rental_fields


def test_normalize_rental_fields() -> None:
    assert normalize_rental_field("monthly_rent_inr", "Rs. 28,500/-") == 28500
    assert normalize_rental_field("rent_escalation_pct", "7.5%") == 7.5
    assert normalize_rental_field("lease_start_date", "1st April 2025") == "2025-04-01"
    assert normalize_rental_field("lease_end_date", "01/03/2026") == "2026-03-01"
    assert normalize_rental_field("maintenance_responsibility", "Paid by Licensor") == "landlord"
    assert normalize_rental_field("maintenance_responsibility", "Shared equally (50%)") == "shared"


def test_validate_rental_fields_catches_inconsistencies() -> None:
    bad_fields = {
        "monthly_rent_inr": FieldResult(status="found", value=-500),
        "tenure_months": FieldResult(status="found", value=11),
        "lock_in_months": FieldResult(status="found", value=18),
        "lease_start_date": FieldResult(status="found", value="2025-06-01"),
        "lease_end_date": FieldResult(status="found", value="2025-05-01"),
    }
    errors = validate_rental_fields(bad_fields)
    assert "monthly_rent_inr" in errors
    assert "lock_in_months" in errors
    assert "lease_end_date" in errors


def test_validate_rental_fields_passes_valid_data() -> None:
    good_fields = {
        "monthly_rent_inr": FieldResult(status="found", value=25000),
        "security_deposit_inr": FieldResult(status="found", value=75000),
        "tenure_months": FieldResult(status="found", value=11),
        "lock_in_months": FieldResult(status="found", value=6),
        "notice_period_days": FieldResult(status="found", value=30),
        "rent_escalation_pct": FieldResult(status="found", value=5.0),
        "maintenance_responsibility": FieldResult(status="found", value="tenant"),
        "lease_start_date": FieldResult(status="found", value="2025-04-01"),
        "lease_end_date": FieldResult(status="found", value="2026-03-01"),
    }
    assert validate_rental_fields(good_fields) == {}

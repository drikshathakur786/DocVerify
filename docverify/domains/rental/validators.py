"""Domain normalization, rule validators, and DomainSpec registration for rentals."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from docverify.core.domain import DomainSpec, domain_registry
from docverify.core.schemas import FieldResult
from docverify.domains.rental.prompts import build_rental_extraction_prompt
from docverify.domains.rental.schema import RentalAgreementExtraction

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
)

_ORDINAL_SUFFIX_RE = re.compile(r"(\d+)(st|nd|rd|th)\b", re.IGNORECASE)
_NUM_RE = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")


def parse_number(raw: Any) -> float | None:
    """Parse an integer or float from strings like 'Rs. 25,000/-' or '5%'."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).strip()
    match = _NUM_RE.search(text)
    if not match:
        return None
    return float(match.group(0).replace(",", ""))


def parse_date_value(raw: Any) -> date | None:
    """Parse common Indian and ISO date formats into a `datetime.date`."""
    if raw is None:
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, datetime):
        return raw.date()
    cleaned = _ORDINAL_SUFFIX_RE.sub(r"\1", str(raw).strip())
    cleaned = re.sub(r"\s+", " ", cleaned)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def normalize_maintenance(raw: Any) -> str | None:
    """Normalize maintenance responsibility into 'tenant', 'landlord', or 'shared'."""
    if raw is None:
        return None
    val = str(raw).strip().lower()
    if val in {"tenant", "landlord", "shared"}:
        return val
    if "shared" in val or "both" in val or "equally" in val or "50%" in val:
        return "shared"
    if any(tok in val for tok in ("tenant", "licensee", "lessee")):
        return "tenant"
    if any(tok in val for tok in ("landlord", "licensor", "lessor", "owner")):
        return "landlord"
    return val


def normalize_rental_field(field_name: str, value: Any) -> Any:
    """Normalize a rental field value into its canonical Python representation."""
    if value is None:
        return None
    if field_name in {
        "monthly_rent_inr",
        "security_deposit_inr",
        "tenure_months",
        "lock_in_months",
        "notice_period_days",
    }:
        num = parse_number(value)
        return int(round(num)) if num is not None else value
    if field_name == "rent_escalation_pct":
        num = parse_number(value)
        return round(num, 2) if num is not None else value
    if field_name in {"lease_start_date", "lease_end_date"}:
        parsed = parse_date_value(value)
        return parsed.isoformat() if parsed else value
    if field_name == "maintenance_responsibility":
        return normalize_maintenance(value)
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value).strip()
    return value


def validate_rental_fields(fields: dict[str, FieldResult[Any]]) -> dict[str, list[str]]:
    """Run deterministic domain sanity & cross-field consistency checks."""
    errors: dict[str, list[str]] = {}

    def add_error(field: str, msg: str) -> None:
        errors.setdefault(field, []).append(msg)

    def found_val(name: str) -> Any:
        res = fields.get(name)
        if res and res.status == "found":
            return res.value
        return None

    rent = found_val("monthly_rent_inr")
    if rent is not None and (not isinstance(rent, (int, float)) or rent <= 0):
        add_error("monthly_rent_inr", f"monthly_rent_inr must be > 0, got {rent!r}")

    deposit = found_val("security_deposit_inr")
    if deposit is not None and (not isinstance(deposit, (int, float)) or deposit < 0):
        add_error("security_deposit_inr", f"security_deposit_inr must be >= 0, got {deposit!r}")

    tenure = found_val("tenure_months")
    if tenure is not None and (not isinstance(tenure, (int, float)) or tenure <= 0):
        add_error("tenure_months", f"tenure_months must be > 0, got {tenure!r}")

    lock_in = found_val("lock_in_months")
    if lock_in is not None:
        if not isinstance(lock_in, (int, float)) or lock_in < 0:
            add_error("lock_in_months", f"lock_in_months must be >= 0, got {lock_in!r}")
        elif tenure is not None and isinstance(tenure, (int, float)) and lock_in > tenure:
            add_error(
                "lock_in_months",
                f"lock_in_months ({lock_in}) cannot exceed tenure_months ({tenure})",
            )

    notice = found_val("notice_period_days")
    if notice is not None and (not isinstance(notice, (int, float)) or notice < 0):
        add_error("notice_period_days", f"notice_period_days must be >= 0, got {notice!r}")

    esc = found_val("rent_escalation_pct")
    if esc is not None and (not isinstance(esc, (int, float)) or esc < 0 or esc > 100):
        add_error("rent_escalation_pct", f"rent_escalation_pct must be in [0, 100], got {esc!r}")

    maint = found_val("maintenance_responsibility")
    if maint is not None and maint not in {"tenant", "landlord", "shared"}:
        add_error(
            "maintenance_responsibility",
            f"maintenance_responsibility must be tenant/landlord/shared, got {maint!r}",
        )

    start_raw = found_val("lease_start_date")
    end_raw = found_val("lease_end_date")
    start_dt = parse_date_value(start_raw) if start_raw is not None else None
    end_dt = parse_date_value(end_raw) if end_raw is not None else None
    if start_raw is not None and start_dt is None:
        add_error("lease_start_date", f"Invalid lease_start_date: {start_raw!r}")
    if end_raw is not None and end_dt is None:
        add_error("lease_end_date", f"Invalid lease_end_date: {end_raw!r}")

    if start_dt and end_dt:
        if end_dt <= start_dt:
            add_error(
                "lease_end_date",
                f"lease_end_date ({end_dt}) must be after lease_start_date ({start_dt})",
            )
        elif tenure is not None and isinstance(tenure, (int, float)):
            approx_months = (end_dt.year - start_dt.year) * 12 + (end_dt.month - start_dt.month)
            if end_dt.day >= start_dt.day - 2:
                approx_months_rounded = approx_months + (1 if end_dt.day >= 27 and start_dt.day == 1 else 0)
            else:
                approx_months_rounded = approx_months
            if abs(approx_months_rounded - tenure) > 1 and abs(approx_months - tenure) > 1:
                add_error(
                    "tenure_months",
                    f"tenure_months ({tenure}) is inconsistent with dates {start_dt} to {end_dt}",
                )

    return errors


class RentalDomainSpec(DomainSpec):
    """DomainSpec implementation for Indian residential rental agreements."""

    name = "rental"
    schema_cls = RentalAgreementExtraction

    def build_extraction_prompt(
        self,
        document_text: str,
        field_names: list[str] | None = None,
    ) -> tuple[str, str]:
        return build_rental_extraction_prompt(document_text, field_names)

    def normalize_value(self, field_name: str, value: Any) -> Any:
        return normalize_rental_field(field_name, value)

    def validate_extraction(self, fields: dict[str, FieldResult[Any]]) -> dict[str, list[str]]:
        return validate_rental_fields(fields)


def register_rental_domain() -> RentalDomainSpec:
    """Instantiate and register the rental domain in the global registry."""
    spec = RentalDomainSpec()
    domain_registry.register(spec)
    return spec


RENTAL_DOMAIN = register_rental_domain()

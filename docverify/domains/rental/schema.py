"""Pydantic v2 schema for Indian residential rental agreement extraction."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from docverify.core.schemas import FieldResult

MaintenanceOwner = Literal["tenant", "landlord", "shared"]


class RentalAgreementExtraction(BaseModel):
    """Structured terms extracted from an Indian residential rental agreement."""

    landlord_name: FieldResult[str] = Field(default_factory=FieldResult.not_found)
    tenant_name: FieldResult[str] = Field(default_factory=FieldResult.not_found)
    property_address: FieldResult[str] = Field(default_factory=FieldResult.not_found)
    monthly_rent_inr: FieldResult[int] = Field(default_factory=FieldResult.not_found)
    security_deposit_inr: FieldResult[int] = Field(default_factory=FieldResult.not_found)
    tenure_months: FieldResult[int] = Field(default_factory=FieldResult.not_found)
    lock_in_months: FieldResult[int] = Field(default_factory=FieldResult.not_found)
    notice_period_days: FieldResult[int] = Field(default_factory=FieldResult.not_found)
    rent_escalation_pct: FieldResult[float] = Field(default_factory=FieldResult.not_found)
    maintenance_responsibility: FieldResult[MaintenanceOwner] = Field(
        default_factory=FieldResult.not_found
    )
    termination_penalty: FieldResult[str] = Field(default_factory=FieldResult.not_found)
    lease_start_date: FieldResult[date] = Field(default_factory=FieldResult.not_found)
    lease_end_date: FieldResult[date] = Field(default_factory=FieldResult.not_found)


RENTAL_FIELD_DESCRIPTIONS: dict[str, str] = {
    "landlord_name": "Full name of the Landlord / Licensor / Lessor (string).",
    "tenant_name": "Full name of the Tenant / Licensee / Lessee (string).",
    "property_address": "Full address of the rented residential premises (string).",
    "monthly_rent_inr": "Monthly rent or license fee in INR as an integer (e.g. 25000). Exclude parking or maintenance unless explicitly bundled as rent.",
    "security_deposit_inr": "Refundable security deposit in INR as an integer (e.g. 100000).",
    "tenure_months": "Total lease/license duration in whole months as an integer (e.g. 11).",
    "lock_in_months": "Minimum lock-in period in whole months as an integer (0 if explicitly 'no lock-in').",
    "notice_period_days": "Notice period for termination in days as an integer (convert 1 month = 30 days, 2 months = 60 days).",
    "rent_escalation_pct": "Annual rent escalation percentage as a float (e.g. 5.0 for 5%).",
    "maintenance_responsibility": "Who pays regular society/building maintenance: exactly one of 'tenant', 'landlord', or 'shared'.",
    "termination_penalty": "Consequence or penalty for early termination / breach during lock-in (short string summary).",
    "lease_start_date": "Commencement date of the lease in ISO YYYY-MM-DD format.",
    "lease_end_date": "Expiration/end date of the lease in ISO YYYY-MM-DD format.",
}

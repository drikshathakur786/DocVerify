"""Synthetic dataset generator for Indian residential rental agreements with ground truth."""

from __future__ import annotations

import argparse
import calendar
import json
import random
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from docverify.core.logging import get_logger

logger = get_logger(__name__)

_LANDLORDS = [
    "Rajeshwari Kulkarni",
    "Suresh Chandra Nair",
    "Vikramaditya Mehta",
    "Ananya Deshmukh",
    "Harishankar Iyer",
    "Meenakshi Sundaram",
    "Prakashchand Jain",
    "Devika Chatterjee",
    "Raghavendra Rao",
    "Nandini Kapoor",
]

_TENANTS = [
    "Karthik Subramanian",
    "Priya Malhotra",
    "Siddharth Verma",
    "Aishwarya Menon",
    "Rohan Joshi",
    "Sneha Banerjee",
    "Arjun Nambiar",
    "Pooja Deshpande",
    "Nikhil Agarwal",
    "Tanvi Kulkarni",
]

_PROPERTIES = [
    "Flat No. 402, Lotus Residency, 12th Main, Indiranagar, Bengaluru - 560038",
    "Apartment 7B, Sea Breeze CHS, Bandra West, Mumbai - 400050",
    "Flat 301, Gulmohar Heights, Kothrud, Pune - 411038",
    "House No. B-44, Second Floor, Greater Kailash Part I, New Delhi - 110048",
    "Flat 904, Emerald Towers, Madhapur, Hyderabad - 500081",
    "Door No. 18/2, Pearl Enclave, Adyar, Chennai - 600020",
    "Flat 205, Shanti Vihar, Satellite Road, Ahmedabad - 380015",
    "Unit 601, Green Park Apartments, Salt Lake Sector V, Kolkata - 700091",
]

_PENALTY_CLAUSES = [
    ("Forfeiture of 1 month rent for early exit during lock-in", "1 month rent forfeiture during lock-in"),
    ("Tenant shall pay 2 months rent as liquidated damages for premature vacating", "2 months rent liquidated damages"),
    ("Security deposit shall be forfeited in full upon breach of lock-in period", "Full security deposit forfeiture"),
    ("Penalty equal to remaining lock-in period rent or 1 month rent, whichever is lower", "Remaining lock-in or 1 month rent"),
]

_LAYOUTS = ("leave_and_license", "lease_deed", "tabular_summary", "compact_agreement")


@dataclass(frozen=True)
class ClauseArtifact:
    """A single generated clause with its ground-truth field mapping."""

    heading: str
    body: str
    field_values: dict[str, Any]
    evidence_targets: dict[str, str]


def _add_months(start: date, months: int) -> date:
    total_months = start.month - 1 + months
    year = start.year + total_months // 12
    month = total_months % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(start.day, last_day)
    return date(year, month, day)


def _format_inr(rng: random.Random, amount: int) -> str:
    formatted = f"{amount:,}"
    return rng.choice(
        [
            f"Rs. {formatted}/-",
            f"INR {amount}",
            f"₹{formatted}",
            f"Rupees {formatted}/- only",
        ]
    )


def _format_date(rng: random.Random, dt: date) -> str:
    return rng.choice(
        [
            dt.strftime("%Y-%m-%d"),
            dt.strftime("%d/%m/%Y"),
            dt.strftime("%d %B %Y"),
            dt.strftime("%d-%m-%Y"),
        ]
    )


def _apply_typos(rng: random.Random, text: str) -> str:
    replacements = [
        ("Security Deposit", "Securty Depost"),
        ("Agreement", "Agrement"),
        ("Monthly", "Montly"),
        ("Maintenance", "Maintenence"),
        ("Termination", "Terminaton"),
    ]
    chosen = rng.sample(replacements, k=min(2, len(replacements)))
    out = text
    for old, new in chosen:
        if old in out:
            out = out.replace(old, new, 1)
    return out


def _build_clauses(
    rng: random.Random,
    params: dict[str, Any],
    omit_fields: set[str],
    add_distractors: bool,
    contradict_rent: bool,
) -> list[ClauseArtifact]:
    clauses: list[ClauseArtifact] = []

    rent_str = _format_inr(rng, params["monthly_rent_inr"])
    deposit_str = _format_inr(rng, params["security_deposit_inr"])
    start_str = _format_date(rng, params["lease_start_date"])
    end_str = _format_date(rng, params["lease_end_date"])

    # 1. Parties & Premises (always present)
    party_line = (
        f"This residential rental agreement is made between {params['landlord_name']} "
        f"(hereinafter referred to as the Landlord/Licensor) and {params['tenant_name']} "
        f"(hereinafter referred to as the Tenant/Licensee) for the residential premises at "
        f"{params['property_address']}."
    )
    clauses.append(
        ClauseArtifact(
            heading="Parties and Demised Premises",
            body=party_line,
            field_values={
                "landlord_name": params["landlord_name"],
                "tenant_name": params["tenant_name"],
                "property_address": params["property_address"],
            },
            evidence_targets={
                "landlord_name": party_line,
                "tenant_name": party_line,
                "property_address": party_line,
            },
        )
    )

    # 2. Tenure & Dates
    tenure_sentence = (
        f"The lease tenure shall be {params['tenure_months']} months, commencing on "
        f"{start_str} and expiring on {end_str}."
    )
    clauses.append(
        ClauseArtifact(
            heading="Term and Duration",
            body=tenure_sentence,
            field_values={
                "tenure_months": params["tenure_months"],
                "lease_start_date": params["lease_start_date"].isoformat(),
                "lease_end_date": params["lease_end_date"].isoformat(),
            },
            evidence_targets={
                "tenure_months": tenure_sentence,
                "lease_start_date": tenure_sentence,
                "lease_end_date": tenure_sentence,
            },
        )
    )

    # 3. Rent
    if contradict_rent:
        draft_rent = params["monthly_rent_inr"] - 4000
        rent_body = (
            f"Preliminary draft discussions referenced a monthly sum of {_format_inr(rng, draft_rent)}, "
            f"which stands superseded. The agreed monthly rent payable on or before the 5th of each "
            f"month is {rent_str}."
        )
    else:
        rent_body = rng.choice(
            [
                f"The Tenant shall pay a monthly rent of {rent_str} on or before the 5th day of every calendar month.",
                f"Monthly license fee for the premises is fixed at {rent_str}, payable in advance.",
            ]
        )
    if add_distractors:
        parking_fee = rng.choice([1500, 2000, 2500])
        prev_rent = params["monthly_rent_inr"] - 3000
        rent_body += (
            f" (Note: the previous occupant paid Rs. {prev_rent:,}/- in 2023, and optional covered "
            f"car parking is charged separately at Rs. {parking_fee:,}/- per month.)"
        )
    clauses.append(
        ClauseArtifact(
            heading="Monthly Rent",
            body=rent_body,
            field_values={"monthly_rent_inr": params["monthly_rent_inr"]},
            evidence_targets={"monthly_rent_inr": rent_body},
        )
    )

    # 4. Security Deposit
    dep_body = (
        f"The Tenant has paid an interest-free refundable Security Deposit of {deposit_str}, "
        f"refundable upon peaceful handover of vacant possession."
    )
    if add_distractors:
        brokerage = rng.choice([12000, 15000, 20000])
        dep_body += f" One-time brokerage charges of Rs. {brokerage:,}/- and stamp duty of Rs. 1,500/- are non-refundable."
    clauses.append(
        ClauseArtifact(
            heading="Security Deposit",
            body=dep_body,
            field_values={"security_deposit_inr": params["security_deposit_inr"]},
            evidence_targets={"security_deposit_inr": dep_body},
        )
    )

    # 5. Lock-in period (optional for abstention testing)
    if "lock_in_months" not in omit_fields:
        lock_body = (
            f"Both parties agree to a minimum lock-in period of {params['lock_in_months']} months "
            f"from the commencement date during which neither party may terminate without penalty."
        )
        clauses.append(
            ClauseArtifact(
                heading="Lock-in Period",
                body=lock_body,
                field_values={"lock_in_months": params["lock_in_months"]},
                evidence_targets={"lock_in_months": lock_body},
            )
        )

    # 6. Notice period (optional)
    if "notice_period_days" not in omit_fields:
        days = params["notice_period_days"]
        notice_phrase = (
            f"{days // 30} month(s) ({days} days)" if days in (30, 60, 90) and rng.random() < 0.5 else f"{days} days"
        )
        notice_body = (
            f"After the lock-in period, either party may terminate this agreement by giving "
            f"{notice_phrase} prior written notice to the other party."
        )
        clauses.append(
            ClauseArtifact(
                heading="Notice Period",
                body=notice_body,
                field_values={"notice_period_days": days},
                evidence_targets={"notice_period_days": notice_body},
            )
        )

    # 7. Rent Escalation (optional)
    if "rent_escalation_pct" not in omit_fields:
        esc = params["rent_escalation_pct"]
        esc_body = (
            f"Upon renewal after each 12-month cycle, the monthly rent shall be subject to an "
            f"annual escalation of {esc}% over the prevailing rent."
        )
        clauses.append(
            ClauseArtifact(
                heading="Rent Escalation",
                body=esc_body,
                field_values={"rent_escalation_pct": esc},
                evidence_targets={"rent_escalation_pct": esc_body},
            )
        )

    # 8. Maintenance Responsibility (optional)
    if "maintenance_responsibility" not in omit_fields:
        maint = params["maintenance_responsibility"]
        if maint == "tenant":
            maint_body = "Regular monthly society Maintenance charges and utility bills shall be borne solely by the Tenant."
        elif maint == "landlord":
            maint_body = "All monthly housing society Maintenance charges shall be paid directly by the Landlord."
        else:
            maint_body = "Monthly society Maintenance charges shall be shared equally (50% each) between Landlord and Tenant."
        clauses.append(
            ClauseArtifact(
                heading="Maintenance Charges",
                body=maint_body,
                field_values={"maintenance_responsibility": maint},
                evidence_targets={"maintenance_responsibility": maint_body},
            )
        )

    # 9. Termination Penalty (optional)
    if "termination_penalty" not in omit_fields:
        pen_text, pen_norm = params["termination_penalty_pair"]
        pen_body = f"Early Termination Penalty: {pen_text}."
        clauses.append(
            ClauseArtifact(
                heading="Termination and Penalty",
                body=pen_body,
                field_values={"termination_penalty": pen_norm},
                evidence_targets={"termination_penalty": pen_body},
            )
        )

    return clauses


def _render_document(
    rng: random.Random,
    layout: str,
    clauses: list[ClauseArtifact],
    add_typos: bool,
) -> str:
    # Keep Parties first, shuffle remaining clauses to vary clause order.
    head = clauses[0]
    rest = clauses[1:]
    rng.shuffle(rest)
    ordered = [head, *rest]

    if layout == "leave_and_license":
        title = "LEAVE AND LICENSE AGREEMENT"
        lines = [title, "=" * len(title), ""]
        for idx, cl in enumerate(ordered, start=1):
            lines.append(f"{idx}. {cl.heading.upper()}: {cl.body}")
            lines.append("")
    elif layout == "lease_deed":
        title = "RESIDENTIAL LEASE DEED"
        lines = [title, "-" * len(title), ""]
        for idx, cl in enumerate(ordered, start=1):
            lines.append(f"ARTICLE {idx} - {cl.heading}")
            lines.append(cl.body)
            lines.append("")
    elif layout == "tabular_summary":
        title = "RESIDENTIAL RENTAL AGREEMENT (SUMMARY & CLAUSES)"
        lines = [title, "", "| Clause | Terms |", "| --- | --- |"]
        for cl in ordered[:3]:
            lines.append(f"| {cl.heading} | {cl.body} |")
        lines.append("")
        for idx, cl in enumerate(ordered[3:], start=1):
            lines.append(f"Clause {idx}. {cl.heading}: {cl.body}")
            lines.append("")
    else:
        title = "FLAT RENTAL AGREEMENT"
        lines = [title, ""]
        for idx, cl in enumerate(ordered, start=1):
            lines.append(f"({idx}) {cl.heading} - {cl.body}")

    lines.append("IN WITNESS WHEREOF the parties have signed this agreement on the date written above.")
    doc_text = "\n".join(lines)

    if add_typos:
        doc_text = _apply_typos(rng, doc_text)
    return doc_text


def _locate_ground_truth(
    doc_text: str,
    clauses: list[ClauseArtifact],
    all_fields: list[str],
) -> dict[str, dict[str, Any]]:
    gt: dict[str, dict[str, Any]] = {
        name: {"status": "not_found", "value": None, "evidence_quote": None, "char_span": None}
        for name in all_fields
    }

    for cl in clauses:
        for field_name, val in cl.field_values.items():
            target_quote = cl.evidence_targets[field_name]
            idx = doc_text.find(target_quote)
            if idx == -1:
                # Typo perturbation may have altered a word inside the sentence; locate the fuzzy-preserved line.
                prefix = target_quote[:24]
                idx = doc_text.find(prefix)
                if idx != -1:
                    end_idx = doc_text.find("\n", idx)
                    end_idx = end_idx if end_idx != -1 else len(doc_text)
                    actual_quote = doc_text[idx:end_idx].rstrip(" |")
                else:
                    actual_quote = target_quote
                    idx = 0
            else:
                actual_quote = target_quote

            span = [idx, idx + len(actual_quote)] if idx >= 0 and actual_quote in doc_text else None
            gt[field_name] = {
                "status": "found",
                "value": val,
                "evidence_quote": actual_quote,
                "char_span": span,
            }

    return gt


def generate_agreement(
    doc_id: str,
    split: str,
    seed: int,
    all_fields: list[str],
) -> tuple[str, dict[str, Any]]:
    """Generate one synthetic rental agreement and its exact ground-truth record."""
    rng = random.Random(seed)
    layout = rng.choice(_LAYOUTS)

    start_year = rng.choice([2024, 2025, 2026])
    start_month = rng.randint(1, 12)
    start_day = rng.choice([1, 5, 10, 15])
    start_dt = date(start_year, start_month, start_day)
    tenure = rng.choice([11, 12, 24, 36])
    end_dt = _add_months(start_dt, tenure)

    rent = rng.randrange(14000, 75000, 1000)
    deposit_mult = rng.choice([2, 3, 5, 6, 10])
    deposit = rent * deposit_mult
    lock_in = rng.choice([0, 3, 6, 11]) if tenure >= 11 else 0
    if lock_in > tenure:
        lock_in = tenure // 2
    notice_days = rng.choice([30, 45, 60, 90])
    esc = rng.choice([5.0, 7.5, 8.0, 10.0])
    maint = rng.choice(["tenant", "landlord", "shared"])
    pen_pair = rng.choice(_PENALTY_CLAUSES)

    params = {
        "landlord_name": rng.choice(_LANDLORDS),
        "tenant_name": rng.choice(_TENANTS),
        "property_address": rng.choice(_PROPERTIES),
        "monthly_rent_inr": rent,
        "security_deposit_inr": deposit,
        "tenure_months": tenure,
        "lock_in_months": lock_in,
        "notice_period_days": notice_days,
        "rent_escalation_pct": esc,
        "maintenance_responsibility": maint,
        "termination_penalty_pair": pen_pair,
        "lease_start_date": start_dt,
        "lease_end_date": end_dt,
    }

    optional_pool = [
        "lock_in_months",
        "notice_period_days",
        "rent_escalation_pct",
        "maintenance_responsibility",
        "termination_penalty",
    ]
    noise_tags: list[str] = []
    omit_fields: set[str] = set()
    if rng.random() < 0.40:
        k = rng.randint(1, 3)
        omit_fields = set(rng.sample(optional_pool, k=k))
        noise_tags.append("missing_fields")

    add_distractors = rng.random() < 0.50
    if add_distractors:
        noise_tags.append("distractors")

    add_typos = rng.random() < 0.25
    if add_typos:
        noise_tags.append("typos")

    contradict_rent = rng.random() < 0.20
    if contradict_rent:
        noise_tags.append("contradictory_clause")

    clauses = _build_clauses(rng, params, omit_fields, add_distractors, contradict_rent)
    doc_text = _render_document(rng, layout, clauses, add_typos)
    gt_fields = _locate_ground_truth(doc_text, clauses, all_fields)

    record = {
        "doc_id": doc_id,
        "domain": "rental",
        "split": split,
        "layout": layout,
        "noise_tags": noise_tags,
        "text": doc_text,
        "ground_truth": gt_fields,
    }
    return doc_text, record


_PUBLIC_SAMPLE_SPECS: list[dict[str, Any]] = [
    {
        "doc_id": "pub_maharashtra_01",
        "text": (
            "LEAVE AND LICENSE AGREEMENT (MAHARASHTRA FORMAT)\n\n"
            "This Agreement is executed at Pune on 01/05/2025 between Anand Prakash Gokhale "
            "(Licensor) and Neha Vivek Sawant (Licensee) for Flat No. 12, Akshay Residency, "
            "Baner Road, Pune - 411045.\n\n"
            "1. Period: The License shall be for a period of 11 months commencing from 2025-05-01 "
            "and ending on 2026-04-01.\n"
            "2. License Fee: The Licensee shall pay monthly license fee of Rs. 32,000/- on or before "
            "the 5th of each month. Society parking of Rs. 1,500/- is separate.\n"
            "3. Deposit: Interest-free refundable security deposit of Rs. 90,000/-.\n"
            "4. Lock-in & Notice: Lock-in period is 6 months. Thereafter, 30 days written notice "
            "is required by either party.\n"
            "5. Maintenance: Monthly society maintenance charges shall be borne by the Licensor.\n"
            "6. Escalation: 5% annual escalation upon renewal.\n"
            "7. Early Exit: Early termination during lock-in attracts 1 month rent forfeiture.\n"
        ),
        "ground_truth": {
            "landlord_name": "Anand Prakash Gokhale",
            "tenant_name": "Neha Vivek Sawant",
            "property_address": "Flat No. 12, Akshay Residency, Baner Road, Pune - 411045",
            "monthly_rent_inr": 32000,
            "security_deposit_inr": 90000,
            "tenure_months": 11,
            "lock_in_months": 6,
            "notice_period_days": 30,
            "rent_escalation_pct": 5.0,
            "maintenance_responsibility": "landlord",
            "termination_penalty": "1 month rent forfeiture",
            "lease_start_date": "2025-05-01",
            "lease_end_date": "2026-04-01",
        },
    },
    {
        "doc_id": "pub_karnataka_02",
        "text": (
            "RESIDENTIAL RENTAL AGREEMENT (BENGALURU)\n\n"
            "Made between Ramesh Babu Gowda (Owner/Landlord) and Divya Krishnan (Tenant) for "
            "House No. 23, 4th Cross, Koramangala 4th Block, Bengaluru - 560034.\n\n"
            "Term: 11 months from 2025-06-01 to 2026-05-01.\n"
            "Rent: INR 42000 per month. Security Deposit: INR 200000 refundable.\n"
            "Notice Period: 60 days prior notice in writing.\n"
            "Maintenance: Tenant shall pay all monthly apartment maintenance charges directly to the association.\n"
            "Note: Lock-in period and annual escalation are not applicable and omitted by mutual consent.\n"
        ),
        "ground_truth": {
            "landlord_name": "Ramesh Babu Gowda",
            "tenant_name": "Divya Krishnan",
            "property_address": "House No. 23, 4th Cross, Koramangala 4th Block, Bengaluru - 560034",
            "monthly_rent_inr": 42000,
            "security_deposit_inr": 200000,
            "tenure_months": 11,
            "lock_in_months": None,
            "notice_period_days": 60,
            "rent_escalation_pct": None,
            "maintenance_responsibility": "tenant",
            "termination_penalty": None,
            "lease_start_date": "2025-06-01",
            "lease_end_date": "2026-05-01",
        },
    },
    {
        "doc_id": "pub_delhi_03",
        "text": (
            "LEASE DEED - NEW DELHI\n\n"
            "Lessor: Sanjay Kumar Bansal\nLessee: Kritika Arora\n"
            "Premises: Second Floor, C-19, Vasant Kunj, New Delhi - 110070.\n\n"
            "Article 1 (Tenure): 24 months starting 2025-01-01 and ending 2027-01-01.\n"
            "Article 2 (Rent & Deposit): Monthly rent Rs. 55,000/-; refundable security deposit Rs. 1,10,000/-.\n"
            "Article 3 (Lock-in): 12 months lock-in period.\n"
            "Article 4 (Escalation): Rent shall increase by 10% after 12 months.\n"
            "Article 5 (Maintenance): Building maintenance shared equally between Lessor and Lessee.\n"
            "Article 6 (Notice & Penalty): 60 days notice post lock-in; breach during lock-in requires paying 2 months rent.\n"
        ),
        "ground_truth": {
            "landlord_name": "Sanjay Kumar Bansal",
            "tenant_name": "Kritika Arora",
            "property_address": "Second Floor, C-19, Vasant Kunj, New Delhi - 110070",
            "monthly_rent_inr": 55000,
            "security_deposit_inr": 110000,
            "tenure_months": 24,
            "lock_in_months": 12,
            "notice_period_days": 60,
            "rent_escalation_pct": 10.0,
            "maintenance_responsibility": "shared",
            "termination_penalty": "2 months rent",
            "lease_start_date": "2025-01-01",
            "lease_end_date": "2027-01-01",
        },
    },
    {
        "doc_id": "pub_hyderabad_04",
        "text": (
            "HOUSE RENTAL AGREEMENT (HYDERABAD)\n\n"
            "Between Srinivasulu Reddy (Landlord) and Farhan Ahmed Siddiqui (Tenant) for "
            "Flat 502, Cyber Pearl View, Kondapur, Hyderabad - 500084.\n"
            "Tenure: 12 months from 2025-03-01 to 2026-03-01.\n"
            "Monthly Rent: Rs. 26,000/- per month. Security Deposit: Rs. 52,000/-.\n"
            "Lock-in: 3 months. Notice period: 30 days.\n"
            "Escalation: 7.5% yearly increment. Maintenance: Tenant pays society maintenance.\n"
        ),
        "ground_truth": {
            "landlord_name": "Srinivasulu Reddy",
            "tenant_name": "Farhan Ahmed Siddiqui",
            "property_address": "Flat 502, Cyber Pearl View, Kondapur, Hyderabad - 500084",
            "monthly_rent_inr": 26000,
            "security_deposit_inr": 52000,
            "tenure_months": 12,
            "lock_in_months": 3,
            "notice_period_days": 30,
            "rent_escalation_pct": 7.5,
            "maintenance_responsibility": "tenant",
            "termination_penalty": None,
            "lease_start_date": "2025-03-01",
            "lease_end_date": "2026-03-01",
        },
    },
    {
        "doc_id": "pub_chennai_05",
        "text": (
            "TENANCY AGREEMENT (CHENNAI)\n\n"
            "Landlord: Balasubramanian Venkataraman\nTenant: Gayathri Natarajan\n"
            "Address: No. 14, First Street, Velachery, Chennai - 600042.\n"
            "Duration: 11 months (2025-07-01 to 2026-06-01).\n"
            "Rent: Rs. 22,500/- per month. Advance Security Deposit: Rs. 1,00,000/-.\n"
            "Notice Period: 45 days written notice. Maintenance charges paid by Landlord.\n"
            "Early termination penalty: Full security deposit forfeiture during 6 months lock-in.\n"
        ),
        "ground_truth": {
            "landlord_name": "Balasubramanian Venkataraman",
            "tenant_name": "Gayathri Natarajan",
            "property_address": "No. 14, First Street, Velachery, Chennai - 600042",
            "monthly_rent_inr": 22500,
            "security_deposit_inr": 100000,
            "tenure_months": 11,
            "lock_in_months": 6,
            "notice_period_days": 45,
            "rent_escalation_pct": None,
            "maintenance_responsibility": "landlord",
            "termination_penalty": "Full security deposit forfeiture",
            "lease_start_date": "2025-07-01",
            "lease_end_date": "2026-06-01",
        },
    },
    {
        "doc_id": "pub_ahmedabad_06",
        "text": (
            "LEAVE AND LICENSE DEED (AHMEDABAD)\n\n"
            "Licensor: Bhavesh Patel\nLicensee: Ritu Sharma\n"
            "Premises: Bungalow 8, Suryavanshi Society, Bodakdev, Ahmedabad - 380054.\n"
            "Term: 12 months from 2025-02-01 to 2026-02-01.\n"
            "Monthly Rent: Rs. 35,000/- (previous tenant paid Rs. 29,000/-). Deposit: Rs. 70,000/-.\n"
            "Lock-in: 0 months (no lock-in). Notice: 30 days.\n"
            "Escalation: 8% per annum. Maintenance: Shared equally between Licensor and Licensee.\n"
            "Termination Penalty: 1 month rent for failure to serve notice.\n"
        ),
        "ground_truth": {
            "landlord_name": "Bhavesh Patel",
            "tenant_name": "Ritu Sharma",
            "property_address": "Bungalow 8, Suryavanshi Society, Bodakdev, Ahmedabad - 380054",
            "monthly_rent_inr": 35000,
            "security_deposit_inr": 70000,
            "tenure_months": 12,
            "lock_in_months": 0,
            "notice_period_days": 30,
            "rent_escalation_pct": 8.0,
            "maintenance_responsibility": "shared",
            "termination_penalty": "1 month rent for failure to serve notice",
            "lease_start_date": "2025-02-01",
            "lease_end_date": "2026-02-01",
        },
    },
]


def _build_public_sample_records(all_fields: list[str]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for spec in _PUBLIC_SAMPLE_SPECS:
        text = spec["text"]
        gt_fields: dict[str, dict[str, Any]] = {}
        for field_name in all_fields:
            val = spec["ground_truth"].get(field_name)
            if val is None:
                gt_fields[field_name] = {
                    "status": "not_found",
                    "value": None,
                    "evidence_quote": None,
                    "char_span": None,
                }
            else:
                quote = _find_best_line(text, str(val))
                idx = text.find(quote) if quote else -1
                gt_fields[field_name] = {
                    "status": "found",
                    "value": val,
                    "evidence_quote": quote,
                    "char_span": [idx, idx + len(quote)] if idx >= 0 and quote else None,
                }
        records.append(
            {
                "doc_id": spec["doc_id"],
                "domain": "rental",
                "split": "public_samples",
                "layout": "public_template",
                "noise_tags": ["hand_labeled"],
                "text": text,
                "ground_truth": gt_fields,
            }
        )
    return records


def _find_best_line(text: str, value_str: str) -> str | None:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    normalized_val = re.sub(r"[,]", "", value_str).lower()
    for line in lines:
        normalized_line = re.sub(r"[,]", "", line).lower()
        if normalized_val in normalized_line:
            return line
    return lines[0] if lines else None


def generate_dataset(
    output_dir: Path,
    *,
    dev_count: int = 50,
    test_count: int = 20,
    seed: int = 42,
) -> dict[str, int]:
    """Generate synthetic dev/test splits and public-style sample records to disk."""
    from docverify.domains.rental.schema import RentalAgreementExtraction

    all_fields = list(RentalAgreementExtraction.model_fields.keys())
    dev_dir = output_dir / "synthetic" / "dev"
    test_dir = output_dir / "synthetic" / "test"
    pub_dir = output_dir / "public_samples"
    for d in (dev_dir, test_dir, pub_dir):
        d.mkdir(parents=True, exist_ok=True)

    counts = {"dev": 0, "test": 0, "public_samples": 0}

    for i in range(dev_count):
        doc_id = f"synth_dev_{i + 1:03d}"
        _, record = generate_agreement(doc_id, "dev", seed + i, all_fields)
        (dev_dir / f"{doc_id}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        counts["dev"] += 1

    for i in range(test_count):
        doc_id = f"synth_test_{i + 1:03d}"
        # Offset seed significantly so test split never shares patterns with dev.
        _, record = generate_agreement(doc_id, "test", seed + 10_000 + i, all_fields)
        (test_dir / f"{doc_id}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        counts["test"] += 1

    for record in _build_public_sample_records(all_fields):
        (pub_dir / f"{record['doc_id']}.json").write_text(
            json.dumps(record, indent=2), encoding="utf-8"
        )
        counts["public_samples"] += 1

    logger.info(
        "Generated evaluation datasets",
        extra={"event": "dataset_generated", "output_dir": str(output_dir), **counts},
    )
    return counts


def load_split_records(data_dir: Path, split: str) -> list[dict[str, Any]]:
    """Load all JSON dataset records for `dev`, `test`, or `public_samples`."""
    if split in {"dev", "test"}:
        target = data_dir / "synthetic" / split
    elif split == "public_samples":
        target = data_dir / "public_samples"
    else:
        raise ValueError(f"Unsupported split: {split!r}")

    if not target.exists():
        raise FileNotFoundError(f"Split directory not found: {target}. Run generator first.")

    return [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(target.glob("*.json"))
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic DocVerify rental dataset.")
    parser.add_argument("--output-dir", type=Path, default=Path("data"))
    parser.add_argument("--dev-count", type=int, default=50)
    parser.add_argument("--test-count", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    counts = generate_dataset(
        args.output_dir,
        dev_count=args.dev_count,
        test_count=args.test_count,
        seed=args.seed,
    )
    print(f"Generated dataset: {counts}")


if __name__ == "__main__":
    main()

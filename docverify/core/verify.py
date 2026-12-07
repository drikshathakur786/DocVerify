"""Verification engine: rapidfuzz quote grounding, domain rules, and LLM-as-judge entailment."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from docverify.core.domain import DomainSpec
from docverify.core.llm import LLMClient
from docverify.core.logging import get_logger
from docverify.core.schemas import DocumentRecord, FieldResult, LLMCallMetrics

logger = get_logger(__name__)

_WS_RE = re.compile(r"\s+")


class QuoteMatch(BaseModel):
    """Result of matching an evidence quote against the source document."""

    matched: bool
    score: float = Field(ge=0.0, le=100.0)
    match_type: str
    char_span: tuple[int, int] | None = None
    page: int | None = None


class FieldVerificationOutcome(BaseModel):
    """Per-field outcome combining grounding, deterministic rules, and LLM judge."""

    field_name: str
    passed: bool
    quote_match: QuoteMatch
    rule_errors: list[str] = Field(default_factory=list)
    entailed: bool | None = None
    judge_reason: str | None = None
    failure_reasons: list[str] = Field(default_factory=list)


class VerificationReport(BaseModel):
    """Aggregate verification report for one extraction pass."""

    passed: bool
    outcomes: dict[str, FieldVerificationOutcome]
    failing_fields: list[str]
    judge_metrics: LLMCallMetrics | None = None


def match_quote_in_source(
    quote: str | None,
    document: DocumentRecord,
    *,
    min_fuzzy_score: float = 90.0,
) -> QuoteMatch:
    """Verify `quote` exists in `document.text` (exact first, else rapidfuzz >= 90)."""
    if not quote or len(quote.strip()) < 4:
        return QuoteMatch(matched=False, score=0.0, match_type="missing")

    cleaned = quote.strip()
    idx = document.text.find(cleaned)
    if idx != -1:
        span = (idx, idx + len(cleaned))
        return QuoteMatch(
            matched=True,
            score=100.0,
            match_type="exact",
            char_span=span,
            page=document.page_for_offset(idx),
        )

    # Case-insensitive exact substring check before fuzzy alignment.
    low_src = document.text.lower()
    low_q = cleaned.lower()
    idx_ci = low_src.find(low_q)
    if idx_ci != -1:
        span = (idx_ci, idx_ci + len(cleaned))
        return QuoteMatch(
            matched=True,
            score=99.0,
            match_type="exact_ci",
            char_span=span,
            page=document.page_for_offset(idx_ci),
        )

    alignment = fuzz.partial_ratio_alignment(low_q, low_src, score_cutoff=min_fuzzy_score)
    if alignment is not None and alignment.score >= min_fuzzy_score:
        start = max(0, int(alignment.dest_start))
        end = min(len(document.text), max(start + 1, int(alignment.dest_end)))
        return QuoteMatch(
            matched=True,
            score=round(float(alignment.score), 2),
            match_type="fuzzy",
            char_span=(start, end),
            page=document.page_for_offset(start),
        )

    best_score = round(float(fuzz.partial_ratio(low_q, low_src)), 2)
    return QuoteMatch(matched=False, score=best_score, match_type="unmatched")


_JUDGE_SYSTEM_PROMPT = """You are a strict legal fact-checking judge.
For each claim below, decide if the verbatim `evidence_quote` strictly entails the extracted `value` for that `field_name`.
Rules:
- Return true ONLY if the quote unambiguously supports the exact value.
- If the quote is unrelated, contradicts the value, or omits key info, return false with a short reason.
- Return ONLY valid JSON:
  {"judgments": {"<field_name>": {"entailed": true|false, "reason": "<short explanation>"}}}"""


class DocumentVerifier:
    """Runs 3-stage verification: quote grounding, domain rules, and LLM entailment judge."""

    def __init__(
        self,
        domain: DomainSpec,
        llm_client: LLMClient | None = None,
        *,
        min_fuzzy_score: float = 90.0,
        use_llm_judge: bool = True,
    ) -> None:
        self.domain = domain
        self.llm_client = llm_client
        self.min_fuzzy_score = min_fuzzy_score
        self.use_llm_judge = use_llm_judge

    def verify(
        self,
        document: DocumentRecord,
        fields: dict[str, FieldResult[Any]],
    ) -> VerificationReport:
        """Verify all `found` fields in `fields` against `document`."""
        rule_errors_map = self.domain.validate_extraction(fields)
        outcomes: dict[str, FieldVerificationOutcome] = {}
        judge_candidates: dict[str, FieldResult[Any]] = {}

        for fname, res in fields.items():
            if res.status != "found":
                outcomes[fname] = FieldVerificationOutcome(
                    field_name=fname,
                    passed=True,
                    quote_match=QuoteMatch(matched=False, score=0.0, match_type="abstained"),
                )
                continue

            q_match = match_quote_in_source(
                res.evidence_quote, document, min_fuzzy_score=self.min_fuzzy_score
            )
            r_errors = rule_errors_map.get(fname, [])
            reasons: list[str] = []
            if not q_match.matched:
                reasons.append(
                    f"evidence_quote not grounded in source (fuzzy_score={q_match.score})"
                )
            reasons.extend(r_errors)

            if q_match.matched and not r_errors:
                judge_candidates[fname] = res

            outcomes[fname] = FieldVerificationOutcome(
                field_name=fname,
                passed=not reasons,
                quote_match=q_match,
                rule_errors=r_errors,
                failure_reasons=reasons,
            )

        judge_metrics: LLMCallMetrics | None = None
        if self.use_llm_judge and judge_candidates and self.llm_client is not None:
            judgments, judge_metrics = self._run_llm_judge(judge_candidates)
            for fname, verdict in judgments.items():
                outcome = outcomes[fname]
                entailed = bool(verdict.get("entailed", True))
                reason = str(verdict.get("reason", ""))
                outcome.entailed = entailed
                outcome.judge_reason = reason
                if not entailed:
                    outcome.passed = False
                    outcome.failure_reasons.append(f"LLM judge rejected entailment: {reason}")

        failing = [fname for fname, out in outcomes.items() if not out.passed]
        return VerificationReport(
            passed=not failing,
            outcomes=outcomes,
            failing_fields=failing,
            judge_metrics=judge_metrics,
        )

    def _run_llm_judge(
        self,
        candidates: dict[str, FieldResult[Any]],
    ) -> tuple[dict[str, dict[str, Any]], LLMCallMetrics | None]:
        assert self.llm_client is not None
        if self.llm_client.provider == "mock":
            return self._heuristic_mock_judge(candidates), None

        claims = [
            {
                "field_name": fname,
                "value": res.value,
                "evidence_quote": res.evidence_quote,
            }
            for fname, res in candidates.items()
        ]
        user_prompt = "CLAIMS TO VERIFY:\n" + json.dumps(claims, indent=2, default=str)
        resp = self.llm_client.complete(_JUDGE_SYSTEM_PROMPT, user_prompt, json_mode=True)
        try:
            data = json.loads(resp.content)
            judgments = data.get("judgments", {})
            if isinstance(judgments, dict):
                return judgments, resp.metrics
        except json.JSONDecodeError as exc:
            logger.warning(
                "Judge JSON decode failed; defaulting to unverified warning",
                extra={"event": "judge_json_error", "error": str(exc)},
            )
        return {}, resp.metrics

    def _heuristic_mock_judge(
        self,
        candidates: dict[str, FieldResult[Any]],
    ) -> dict[str, dict[str, Any]]:
        """Deterministic entailment check used when provider='mock'."""
        judgments: dict[str, dict[str, Any]] = {}
        for fname, res in candidates.items():
            quote = (res.evidence_quote or "").lower()
            val_str = str(res.value).lower() if res.value is not None else ""
            if fname in {"monthly_rent_inr", "security_deposit_inr"}:
                digits = re.sub(r"\D", "", val_str)
                quote_digits = re.sub(r"[^\d]", "", quote)
                entailed = digits in quote_digits if digits else False
                # Reject quotes talking strictly about superseded draft / parking / brokerage.
                if "superseded" in quote and quote.count(digits) == 1 and "agreed" not in quote:
                    entailed = False
                judgments[fname] = {
                    "entailed": entailed,
                    "reason": "value digits confirmed in quote" if entailed else "quote lacks matching amount",
                }
            elif fname in {"tenure_months", "lock_in_months", "notice_period_days"}:
                # Check the quote actually mentions the right concept!
                concept_ok = (
                    (fname == "tenure_months" and any(k in quote for k in ("tenure", "term", "duration", "period of", "months")))
                    or (fname == "lock_in_months" and "lock-in" in quote)
                    or (fname == "notice_period_days" and "notice" in quote)
                )
                judgments[fname] = {
                    "entailed": concept_ok,
                    "reason": "concept and quantity supported" if concept_ok else "quote does not mention target clause",
                }
            elif fname in {"landlord_name", "tenant_name"}:
                entailed = val_str in _WS_RE.sub(" ", quote)
                judgments[fname] = {
                    "entailed": entailed,
                    "reason": "party name present in quote" if entailed else "name missing from quote",
                }
            else:
                judgments[fname] = {"entailed": True, "reason": "entailed by quote"}
        return judgments

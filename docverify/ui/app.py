"""Streamlit UI for DocVerify: upload, evidence highlighting, review queue, and Ask mode."""

from __future__ import annotations

import html
import os
from typing import Any

import httpx
import streamlit as st

API_URL = os.getenv("DOCVERIFY_API_URL", "http://localhost:8000")


def render_highlighted_source(text: str, spans: list[tuple[int, int, str]]) -> str:
    """Render HTML-safe document text with `<mark>` highlights for verified evidence spans."""
    if not spans:
        return f"<pre style='white-space: pre-wrap; font-size: 0.9rem;'>{html.escape(text)}</pre>"

    # Merge/sort non-overlapping spans cleanly in reading order.
    ordered = sorted(
        [(max(0, s), min(len(text), e), label) for s, e, label in spans if 0 <= s < e],
        key=lambda x: (x[0], x[1]),
    )
    parts: list[str] = []
    cursor = 0
    for start, end, label in ordered:
        if start < cursor:
            continue
        parts.append(html.escape(text[cursor:start]))
        snippet = html.escape(text[start:end])
        parts.append(
            f"<mark title='{html.escape(label)}' "
            "style='background-color: #ffe58f; padding: 1px 3px; border-radius: 3px;'>"
            f"{snippet}</mark>"
        )
        cursor = end
    parts.append(html.escape(text[cursor:]))
    body = "".join(parts)
    return (
        "<div style='max-height: 460px; overflow-y: auto; border: 1px solid #ddd; "
        "padding: 12px; border-radius: 6px; background: #fafafa; white-space: pre-wrap; "
        f"font-family: monospace; font-size: 0.88rem;'>{body}</div>"
    )


def _api_get(path: str, params: dict[str, Any] | None = None) -> Any:
    resp = httpx.get(f"{API_URL}{path}", params=params, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


def _api_post_json(path: str, payload: dict[str, Any]) -> Any:
    resp = httpx.post(f"{API_URL}{path}", json=payload, timeout=60.0)
    resp.raise_for_status()
    return resp.json()


def main() -> None:
    st.set_page_config(page_title="DocVerify", layout="wide")
    st.title("DocVerify — Grounded Document Verification")
    st.info("Informational tool only. DocVerify does not provide legal advice.")

    with st.sidebar:
        st.subheader("Configuration")
        st.text_input("API URL", value=API_URL, key="api_url_display", disabled=True)
        domain = st.selectbox("Domain", options=["rental"], index=0)
        try:
            health = _api_get("/health")
            st.success(f"API OK ({health['provider']} / {health['model']})")
        except Exception as exc:
            st.warning(f"API unreachable at {API_URL}: {exc}")

    tab_extract, tab_ask, tab_review = st.tabs(["Extract & Evidence", "Ask Mode", "Review Queue"])

    with tab_extract:
        uploaded = st.file_uploader("Upload rental agreement (PDF or TXT)", type=["pdf", "txt"])
        pasted = st.text_area("Or paste agreement text", height=150)

        if st.button("Ingest & Extract", type="primary"):
            try:
                if uploaded is not None:
                    files = {"file": (uploaded.name, uploaded.getvalue(), uploaded.type or "application/octet-stream")}
                    ing_resp = httpx.post(
                        f"{API_URL}/documents/ingest",
                        files=files,
                        data={"domain": domain},
                        timeout=60.0,
                    )
                    ing_resp.raise_for_status()
                    ingest_data = ing_resp.json()
                elif pasted.strip():
                    ingest_data = _api_post_json(
                        "/documents/ingest-text", {"text": pasted, "domain": domain}
                    )
                else:
                    st.warning("Upload a file or paste text first.")
                    st.stop()

                doc_id = ingest_data["doc_id"]
                st.session_state["active_doc_id"] = doc_id
                extraction_out = _api_post_json("/extract", {"doc_id": doc_id, "domain": domain})
                st.session_state["latest_output"] = extraction_out
                st.success(f"Extracted document `{doc_id}` ({ingest_data['chunks_indexed']} chunks)")
            except Exception as exc:
                st.error(f"Extraction failed: {exc}")

        active_doc_id = st.session_state.get("active_doc_id")
        output = st.session_state.get("latest_output")
        if active_doc_id and output:
            result = output["result"]
            fields = result["fields"]
            found_cnt = sum(1 for v in fields.values() if v["status"] == "found")
            abstained_cnt = sum(1 for v in fields.values() if v["status"] == "not_found")
            review_cnt = sum(1 for v in fields.values() if v["status"] == "needs_review")

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Grounded Fields", found_cnt)
            c2.metric("Abstained (not_found)", abstained_cnt)
            c3.metric("Needs Review", review_cnt)
            c4.metric("Latency (ms)", result["metrics"]["latency_ms"])

            rows = [
                {
                    "Field": fname,
                    "Status": entry["status"],
                    "Value": entry["value"],
                    "Page": entry["page"],
                    "Confidence": entry["confidence"],
                    "Evidence Quote": entry["evidence_quote"],
                }
                for fname, entry in fields.items()
            ]
            st.dataframe(rows, use_container_width=True)

            doc_detail = _api_get(f"/documents/{active_doc_id}")
            doc_text = doc_detail["document"]["text"]
            focus_field = st.selectbox(
                "Highlight evidence for field",
                options=["All grounded fields", *list(fields.keys())],
            )
            spans: list[tuple[int, int, str]] = []
            for fname, entry in fields.items():
                if focus_field not in ("All grounded fields", fname):
                    continue
                if entry.get("char_span"):
                    s, e = entry["char_span"]
                    spans.append((s, e, fname))

            st.subheader("Source Document with Grounded Evidence")
            st.markdown(render_highlighted_source(doc_text, spans), unsafe_allow_html=True)

    with tab_ask:
        active_doc_id = st.session_state.get("active_doc_id")
        if not active_doc_id:
            st.info("Ingest a document in the first tab to ask questions about it.")
        else:
            question = st.text_input("Ask a question about the active document")
            if st.button("Ask") and question.strip():
                try:
                    ans = _api_post_json("/ask", {"doc_id": active_doc_id, "question": question})
                    if ans["status"] == "answered":
                        st.success(ans["answer"])
                        for cit in ans["citations"]:
                            st.caption(
                                f"Page {cit['page']} (match {cit['fuzzy_score']}%): \"{cit['quote']}\""
                            )
                    else:
                        st.warning(f"Refused ({ans.get('refusal_reason')}): {ans['answer']}")
                except Exception as exc:
                    st.error(f"Ask request failed: {exc}")

    with tab_review:
        try:
            items = _api_get("/review-queue", params={"status": "pending"})
            if not items:
                st.success("No pending items in the review queue.")
            for item in items:
                with st.expander(f"#{item['id']} — {item['doc_id']} / {item['field_name']}"):
                    st.write("Candidate value:", item["candidate_value"])
                    st.write("Evidence quote:", item["evidence_quote"])
                    st.write("Failure reasons:", item["failure_reasons"])
                    new_val = st.text_input(
                        "Edited value (optional)", key=f"edit_{item['id']}"
                    )
                    col_a, col_e, col_r = st.columns(3)
                    if col_a.button("Approve", key=f"app_{item['id']}"):
                        httpx.patch(
                            f"{API_URL}/review-queue/{item['id']}",
                            json={"status": "approved", "resolved_value": item["candidate_value"]},
                            timeout=15.0,
                        ).raise_for_status()
                        st.rerun()
                    if col_e.button("Save Edit", key=f"sav_{item['id']}") and new_val:
                        httpx.patch(
                            f"{API_URL}/review-queue/{item['id']}",
                            json={"status": "edited", "resolved_value": new_val},
                            timeout=15.0,
                        ).raise_for_status()
                        st.rerun()
                    if col_r.button("Reject", key=f"rej_{item['id']}"):
                        httpx.patch(
                            f"{API_URL}/review-queue/{item['id']}",
                            json={"status": "rejected"},
                            timeout=15.0,
                        ).raise_for_status()
                        st.rerun()
        except Exception as exc:
            st.warning(f"Could not load review queue: {exc}")


if __name__ == "__main__":
    main()

import hashlib
import json
import os
from datetime import datetime
from html import escape
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from groq_fact_checker import MODEL, GroqFactCheckError, run_fact_check, source_host
from report import evidence_csv, printable_report
from screenshot import extract_text
from live_search import run_fact_check as live_check

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
library = json.loads((ROOT / "examples.json").read_text(encoding="utf-8"))
st.set_page_config(page_title="TruthTrace | Evidence desk", page_icon="🔎", layout="wide")

EXAMPLES = {
    "Venus · English": ("Mercury is the hottest planet in our solar system.", [0, 1]),
    "Mars · हिन्दी": ("मंगल ग्रह के दो चंद्रमा हैं।", [2, 3]),
    "Moon · English": ("People can breathe the Moon's atmosphere.", [4]),
}


def load_example():
    post, ids = EXAMPLES[st.session_state["example"]]
    st.session_state.update(post_text=post, selected_sources=ids, research_method="Compare passages")
    for i in range(2):
        st.session_state[f"url{i}"] = ""
        st.session_state[f"p{i}"] = ""


st.markdown("""
<style>
.block-container {max-width:66rem;padding-top:2rem;padding-bottom:4rem}
.tt-header {background:#18333c;border-radius:12px;padding:1.45rem 2rem;margin-bottom:1.5rem;
            border-bottom:4px solid #58bca6}
.tt-header h1 {color:white;font:700 clamp(2.4rem,5vw,3.6rem)/1.1 Georgia,serif;
               letter-spacing:-.05em;padding:0;margin:0 0 .4rem}
.tt-header p {color:#dbede8;margin:0;line-height:1.5}
.tt-verdict {display:inline-block;background:#e9edf0;color:#283d46;border-radius:5px;
             padding:.25rem .65rem;font-weight:700;font-size:.85rem}
.tt-positive {background:#d7f2e5;color:#16543e}
.tt-negative {background:#f9e1dd;color:#772d25}
.tt-mixed {background:#f8eaca;color:#644711}
.tt-passage {color:#243e44;background:#edf4f2;border-left:3px solid #37786d;
             padding:.7rem 1rem;line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere}
.tt-passage mark {background:#ffe29a;color:#342900}
</style>
<header class="tt-header"><h1>TruthTrace</h1>
<p>Check a social post against the evidence.</p></header>
""", unsafe_allow_html=True)

history = st.session_state.setdefault("reports", {})
with st.sidebar:
    st.header("Research settings")
    mode = st.radio("Research method", ["Compare passages", "Live web search"], key="research_method")
    grounded = mode == "Compare passages"
    model = (os.getenv("GROQ_MODEL") or MODEL) if grounded else (os.getenv("GROQ_SEARCH_MODEL") or "openai/gpt-oss-120b")
    st.caption(f"Model · {model}")
    st.divider()
    st.subheader("Try an example")
    st.selectbox("Example claim", list(EXAMPLES), key="example")
    st.button("Load claim and sources", on_click=load_example,
              help="Replaces the current draft and selects its matching passages.")

if "ocr_draft" in st.session_state:
    st.session_state["post_text"] = st.session_state.pop("ocr_draft")
    if st.session_state.pop("ocr_truncated", False):
        st.warning("Only the first 2,500 characters fit. Edit the extracted post before verifying.")

st.header("Check a claim")
post = st.text_area("Social post", key="post_text", max_chars=2500, height=130,
                    placeholder="Paste the statement you want to verify.")
if os.name == "nt":
    with st.expander("Read a screenshot with Windows OCR"):
        upload = st.file_uploader("Screenshot", type=["png", "jpg", "jpeg"])
        language = st.selectbox("Screenshot language", ["en-US", "hi-IN"])
        if st.button("Extract text into post", disabled=upload is None):
            try:
                extracted = extract_text(upload.getvalue(), language)
                st.session_state["ocr_draft"] = extracted[:2500]
                st.session_state["ocr_truncated"] = len(extracted) > 2500
                st.rerun()
            except ValueError as exc:
                st.warning(str(exc))

sources = []
if grounded:
    selected = st.multiselect("Example source passages", range(len(library)),
                              format_func=lambda i: library[i]["title"], max_selections=3, key="selected_sources")
    sources = [library[i] for i in selected]
    if sources:
        with st.expander(f"Preview selected passages ({len(sources)})"):
            for source in sources:
                st.write(source["title"])
                st.caption(source["passage"])
    columns = st.columns(2)
    for i, column in enumerate(columns):
        with column.expander(f"Add your own source {i + 1}"):
            url = st.text_input("Publisher URL (optional)", key=f"url{i}").strip()
            passage = st.text_area("Source passage", key=f"p{i}", max_chars=1200).strip()
            if passage:
                sources.append(dict(title=source_host(url) or "Unattributed passage",
                                    url=url, passage=passage, quality=55 if url else 30))
    st.caption("One Groq request per new check. Only the post and selected passages are sent. Exact repeats reuse this session’s report.")
else:
    st.caption("Uses Groq’s hosted search tool and additional quota. Availability depends on your account. The post is sent to Groq.")
if st.button("Verify claim", type="primary"):
    key = hashlib.sha256(json.dumps([mode, model, post.strip(), sources], sort_keys=True).encode()).hexdigest()
    if not post.strip():
        st.warning("Enter a social post first.")
    elif grounded and not sources:
        st.warning("Select an example source or add a passage first.")
    elif any(s["url"] and not source_host(s["url"]) for s in sources):
        st.warning("Enter a full http or https publisher URL, or leave it blank.")
    else:
        try:
            if key not in history:
                with st.spinner("Comparing evidence…"):
                    report = run_fact_check(post.strip(), sources) if grounded else live_check(post.strip())
                report.update(post=post.strip(), method=mode, time=datetime.now().astimezone().isoformat(timespec="seconds"))
                if len(history) >= 20:
                    del history[next(iter(history))]
                history[key] = report
            st.session_state["selected_report"] = key
        except GroqFactCheckError as exc:
            st.error(str(exc))

if history:
    st.divider()
    st.header("Verification reports")
    selected_key = st.selectbox("Session reports", list(reversed(history)), key="selected_report",
                                format_func=lambda k: f"{history[k]['post'][:55]} · {history[k]['method']} · {history[k]['time']}")
    report = history[selected_key]
    st.caption(f"{report['method']} · {report['model']}")
    st.text(report["post"])
    evidence = [e for c in report["claims"] for e in c["evidence"]]
    counts = st.columns(3)
    counts[0].metric("Claims reviewed", len(report["claims"]))
    counts[1].metric("Supporting citations", sum(e["stance"] == "supports" for e in evidence))
    counts[2].metric("Refuting citations", sum(e["stance"] == "refutes" for e in evidence))
    with st.container(border=True):
        st.subheader("Download report")
        printable, evidence_file, data = st.columns(3)
        printable.download_button("Download report (HTML)", printable_report(report),
                                  file_name="truthtrace-report.html", mime="text/html", type="primary")
        evidence_file.download_button("Evidence table (CSV)", evidence_csv(report),
                                      file_name="truthtrace-evidence.csv", mime="text/csv")
        data.download_button("Download JSON", json.dumps(report, ensure_ascii=False, indent=2),
                             file_name="truthtrace-report.json", mime="application/json")
        st.caption("For a PDF, open the HTML report and choose Print → Save as PDF.")
    for claim in report["claims"]:
        st.subheader(claim["text"])
        verdict = claim["verdict"]
        tone = {"SUPPORTED": "positive", "TRUE": "positive", "CONTRADICTED": "negative",
                "FALSE": "negative", "CONFLICTING EVIDENCE": "mixed", "MISLEADING": "mixed",
                "PARTIALLY TRUE": "mixed"}.get(verdict, "neutral")
        st.markdown(f'<span class="tt-verdict tt-{tone}">{escape(verdict)}</span>', unsafe_allow_html=True)
        local = report["method"] == "Compare passages"
        label = "Evidence strength" if local else "Model confidence estimate"
        st.progress(claim["confidence"], text=f"{label} · {claim['confidence']}/100")
        if local:
            st.caption("Heuristic score. A matching quote confirms its wording. Read it to judge whether the interpretation follows.")
        else:
            st.text(claim["summary"])
            st.text(claim["reasoning"])
            for limitation in claim["limitations"]:
                st.caption(limitation)
        for e in claim["evidence"]:
            with st.expander(f"{e['stance'].upper()} · {e['title']}", expanded=True):
                if e.get("url") and source_host(e["url"]):
                    st.link_button("Open publisher page", e["url"])
                if local:
                    st.caption(f"Source provenance · {e['quality']}/100")
                if local and e.get("quote") and e["quote"] in e.get("passage", ""):
                    before, quote, after = e["passage"].partition(e["quote"])
                    st.caption("Source passage · cited words highlighted")
                    st.markdown(f'<div class="tt-passage">{escape(before)}<mark>{escape(quote)}</mark>'
                                f'{escape(after)}</div>', unsafe_allow_html=True)
                else:
                    st.text(e["quote"])
                st.text(e.get("reason", e.get("reasoning", "")))

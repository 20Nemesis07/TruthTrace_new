"""Portable, printable report with escaped user and model text."""
import csv
from html import escape
from io import StringIO

from groq_fact_checker import source_host


def printable_report(report):
    parts = ['<!doctype html><html><meta charset="utf-8"><title>TruthTrace verification report</title>',
             '<style>body{font:16px/1.5 system-ui;max-width:46rem;margin:2rem auto;padding:1rem}'
             'blockquote{border-left:3px solid #368577;margin:1rem 0;padding-left:1rem}'
             'article{break-inside:avoid}a{overflow-wrap:anywhere}</style><main><h1>TruthTrace verification report</h1>']
    for field in ("post", "method", "model", "time"):
        parts.append(f"<p>{escape(report[field])}</p>")
    for claim in report["claims"]:
        label = "Evidence strength" if report["method"] == "Compare passages" else "Model confidence estimate"
        parts.append(f"<h2>{escape(claim['text'])}</h2><p>{escape(claim['verdict'])} · {label} {claim['confidence']}/100</p>")
        for detail in [claim.get("summary", ""), claim.get("reasoning", ""), *claim.get("limitations", [])]:
            if detail:
                parts.append(f"<p>{escape(detail)}</p>")
        for source in claim["evidence"]:
            parts.append(f"<article><h3>{escape(source['stance'].upper())} · {escape(source['title'])}</h3>")
            if source_host(source["url"]):
                url = escape(source["url"], quote=True)
                parts.append(f'<a href="{url}">{url}</a>')
            if "quality" in source:
                parts.append(f"<p>Source provenance {source['quality']}/100</p>")
            parts.append(f"<blockquote>{escape(source['quote'])}</blockquote>")
            parts.append(f"<p>{escape(source.get('reason', source.get('reasoning', '')))}</p></article>")
    return "".join(parts) + "<footer>Scores are heuristic estimates. Inspect the source context before sharing.</footer></main></html>"


def evidence_csv(report):
    """One row per citation, retaining claims with no evidence."""
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Claim", "Verdict", "Score", "Stance", "Publisher or source",
                     "URL", "Excerpt", "Explanation"])
    for claim in report["claims"]:
        for source in claim["evidence"] or [{}]:
            row = [claim["text"], claim["verdict"], claim["confidence"], source.get("stance", ""),
                   source.get("title", ""), source.get("url", ""), source.get("quote", ""),
                   source.get("reason", source.get("reasoning", ""))]
            writer.writerow(["'" + v if isinstance(v, str) and
                             v.lstrip().startswith(("=", "+", "-", "@")) else v for v in row])
    return output.getvalue().encode("utf-8-sig")

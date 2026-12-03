"""TruthTrace fact-checking engine using Groq's built-in browser_search tool."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from groq import Groq

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)


class GroqFactCheckError(RuntimeError):
    """Readable error raised for configuration or Groq API failures."""


def _domain(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
        return host[4:] if host.startswith("www.") else host
    except ValueError:
        return ""


def _extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise GroqFactCheckError("The model did not return structured JSON. Please try again.")
        try:
            data = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            raise GroqFactCheckError("The model returned malformed JSON. Please try again.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        raise GroqFactCheckError("The model returned an unexpected result format.")
    return data


def run_fact_check(post_text: str, progress=None) -> dict:
    load_dotenv(BASE_DIR / ".env", override=False)
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise GroqFactCheckError("GROQ_API_KEY is missing. Add it to the .env file in the project folder.")

    model = os.getenv("GROQ_SEARCH_MODEL", "openai/gpt-oss-120b").strip()
    if progress:
        progress("Connecting to Groq and starting live browser research…")

    prompt = f'''You are TruthTrace, a careful fact-checking research analyst. Use the browser_search tool to research the post below before deciding any verdict. Search for evidence that supports and challenges each claim. Do not rely on memory as evidence.

Break the post into no more than 3 atomic factual claims. Do not invent claims. Treat opinions, predictions, jokes and subjective statements as non-factual.

Return ONLY valid JSON in this exact structure:
{{"claims":[{{"text":"atomic claim","is_factual":true,"verdict":"TRUE|FALSE|PARTIALLY TRUE|MISLEADING|UNVERIFIED|NOT FACT-CHECKABLE","summary":"short result","reasoning":"explain what the researched evidence says and relevant context","confidence":0,"limitations":["limitation"],"evidence":[{{"url":"full source URL actually found during browser research","title":"source title","stance":"supports|refutes|neutral","quote":"short quote or accurate paraphrase; never fabricate a direct quote","reasoning":"why this source matters"}}]}}]}}

Rules:
- Use current browser search results. Prefer official primary sources, original datasets, government records, peer-reviewed research and reputable independent reporting.
- Search for evidence on both sides. Do not force balance when evidence clearly favours one side.
- Only include URLs actually encountered during browser research. Never invent URLs, titles, quotes, dates or statistics.
- If you cannot verify a source or the evidence is insufficient, use UNVERIFIED.
- If sources conflict, explain the disagreement and normally use PARTIALLY TRUE or UNVERIFIED.
- A social-media post is a lead, not proof. Do not claim to have searched X specifically.
- Confidence is a qualitative model estimate, not a calibrated probability.
- For non-factual statements, use NOT FACT-CHECKABLE, confidence 0 and an empty evidence list.
- Keep each claim and explanation concise.

POST TO CHECK:
{post_text[:5000]}'''

    try:
        if progress:
            progress("Searching the web and comparing sources…")
        client = Groq(api_key=api_key, max_retries=0, timeout=60)
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a rigorous fact-checker. Follow the requested JSON format."},
                {"role": "user", "content": prompt},
            ],
            tools=[{"type": "browser_search"}],
            tool_choice="required",
            temperature=1,
            max_completion_tokens=3500,
            reasoning_effort="low",
        )
    except Exception as exc:
        message = str(exc)
        if "401" in message or "invalid_api_key" in message.lower():
            raise GroqFactCheckError("Groq rejected the API key. Check GROQ_API_KEY in your .env file.") from exc
        if "429" in message or "rate_limit" in message.lower():
            raise GroqFactCheckError("Groq rate or usage limit reached. Check your Groq Console usage.") from exc
        if "model" in message.lower() and ("not found" in message.lower() or "decommission" in message.lower()):
            raise GroqFactCheckError(f"The configured model may be unavailable: {model}. Use openai/gpt-oss-120b.") from exc
        raise GroqFactCheckError("Groq live search failed. Check tool availability, model access and quota in Groq Console.") from exc

    content = completion.choices[0].message.content or ""
    if not content.strip():
        raise GroqFactCheckError("Groq returned an empty response. Please try again.")
    result = _extract_json(content)

    valid_verdicts = {"TRUE", "FALSE", "PARTIALLY TRUE", "MISLEADING", "UNVERIFIED", "NOT FACT-CHECKABLE"}
    valid_stances = {"supports", "refutes", "neutral"}
    claims = []
    all_sources = {}
    for raw in result["claims"][:5]:
        if not isinstance(raw, dict) or not str(raw.get("text", "")).strip():
            continue
        is_factual = bool(raw.get("is_factual", True))
        evidence = []
        raw_evidence = raw.get("evidence", [])
        if isinstance(raw_evidence, list):
            for item in raw_evidence[:10]:
                if not isinstance(item, dict):
                    continue
                url = str(item.get("url", "")).strip()
                if urlparse(url).scheme not in {"http", "https"} or not urlparse(url).netloc:
                    continue
                source = {
                    "url": url,
                    "title": str(item.get("title", _domain(url) or "Source"))[:250],
                    "domain": _domain(url),
                    "stance": str(item.get("stance", "neutral")).lower(),
                    "quote": str(item.get("quote", ""))[:500],
                    "reasoning": str(item.get("reasoning", ""))[:1000],
                }
                if source["stance"] not in valid_stances:
                    source["stance"] = "neutral"
                evidence.append(source)
                all_sources[url] = {"url": url, "title": source["title"], "domain": source["domain"]}

        domains = {e["domain"] for e in evidence if e["domain"] and e["stance"] in {"supports", "refutes"}}
        verdict = str(raw.get("verdict", "UNVERIFIED")).upper()
        if verdict not in valid_verdicts:
            verdict = "UNVERIFIED"
        if not is_factual:
            verdict, evidence = "NOT FACT-CHECKABLE", []
        elif len(domains) < 2:
            verdict = "UNVERIFIED"
        try:
            confidence = max(0, min(100, int(raw.get("confidence", 0))))
        except (TypeError, ValueError):
            confidence = 0
        if not is_factual:
            confidence = 0
        if verdict == "UNVERIFIED":
            confidence = min(confidence, 45)
        limitations = raw.get("limitations", [])
        if not isinstance(limitations, list):
            limitations = []
        claims.append({
            "text": str(raw["text"]).strip(),
            "verdict": verdict,
            "summary": str(raw.get("summary", ""))[:1200],
            "reasoning": str(raw.get("reasoning", ""))[:3500],
            "confidence": confidence,
            "limitations": [str(x)[:400] for x in limitations[:8]],
            "evidence": evidence,
            "independent_domains": len(domains),
        })

    if not claims:
        raise GroqFactCheckError("No factual claims could be extracted. Try pasting a clearer post.")
    return {
        "claims": claims,
        "citations": list(all_sources.values()),
        "model": completion.model or model,
        "note": "Groq browser search was enabled. AI-generated verdicts and source references can still be wrong; open each source and verify its context before relying on the result.",
    }


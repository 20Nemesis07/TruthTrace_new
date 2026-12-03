# TruthTrace

A Streamlit fact-checking desk for social posts in English, Hindi and other languages the configured Groq model understands. Claim text stays in the language of the post and quoted passages keep their original wording.

## Start on Windows

Use Python 3.10+ and run the following in PowerShell from the extracted project directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
.\.venv\Scripts\python -m streamlit run app.py
```

Set GROQ_API_KEY in .env to your own key before launching. Keep the key on the server. The app sends the post and selected passage text to Groq. Live search additionally uses the hosted search tool.

## First check

Paste “Mercury is the hottest planet in our solar system.” Select the NASA and ESA Venus passages, then click **Verify claim**. Read each excerpt and open its publisher page. Try the Hindi version “बुध हमारे सौरमंडल का सबसे गर्म ग्रह है।” or change the post to an unrelated claim to see whether the model abstains.

**Compare passages** defaults to openai/gpt-oss-20b. It makes one request, limits completion to 2,000 tokens, and disables automatic retries. The last 20 successful checks are kept in Streamlit session memory. Repeating identical inputs while the report is retained or downloading the JSON report uses no additional Groq quota. Refreshing the tab can reset the session. Exact limits depend on your organization. See [Groq rate limits](https://console.groq.com/docs/rate-limits).

**Live web search** keeps the original research workflow using GROQ_SEARCH_MODEL and Groq browser search. Budget and account permissions can differ. Its citations and confidence are model-generated. Open the publisher pages to check the wording and date.

## How passage verification works

The system prompt separates instructions from the submitted data, asks for up to three atomic claims, and requests a source ID, stance, exact excerpt and brief justification. Python discards unknown IDs, duplicate citations and excerpts absent from the referenced passage. It derives the verdict from the retained stances. Both directions yield conflicting evidence. No matches yield unverified for factual claims. A valid substring can still be irrelevant or quoted out of context.

Source provenance scores describe how the document entered the app. Bundled agency passages score 90, user-pasted text with a publisher URL scores 55, and unattributed text scores 30. A pasted URL is a user attribution. The app does not fetch or authenticate that passage. Evidence strength uses the highest cited provenance score minus 10, plus 10 for two distinct hostnames. Conflicts score 35 and missing evidence scores zero. Hostnames can share an owner. These scores are heuristics, not calibrated truth probabilities.

## Reproduce validation

Run `python -m unittest -v` in the project environment. These deterministic tests exercise citation handling and verdict logic. For a separate live model evaluation, record the claim, excerpts, model, expected verdict, actual verdict and whether each retained quote justifies its stance. Repeat across a supported claim, its negation, a related opinion, an unrelated post and a Hindi paraphrase.

On Windows, expand **Read a screenshot with Windows OCR**, select English or Hindi and extract the text. The matching Windows OCR language pack must be installed. Review the text before verifying. OCR runs locally and consumes no Groq quota.

To save a PDF, download the printable HTML report, open it in a browser and use Print > Save as PDF.

Use the sidebar to load an English or Hindi example with its matching passages. After verification, the report shows citation counts and highlights the cited words within each supplied passage. Download the evidence table as CSV to review individual citations in a spreadsheet.

"""Read a screenshot with the Windows OCR language pack."""
import subprocess
import tempfile
from pathlib import Path


def extract_text(content, language):
    if len(content) > 8 * 1024 * 1024:
        raise ValueError("Choose a screenshot smaller than 8 MB.")
    with tempfile.TemporaryDirectory() as folder:
        image = Path(folder) / "screenshot"
        image.write_bytes(content)
        try:
            run = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(Path(__file__).with_name("ocr.ps1")), str(image), language],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError("Windows OCR could not finish. Paste the claim below.") from exc
        if run.returncode or not run.stdout.strip():
            raise ValueError("No readable text. Check the OCR language pack or paste the claim below.")
        return run.stdout.strip()

#!/usr/bin/env python3
"""
Fone Tech Edinburgh — Daily Automated QA Health Check (`scripts/daily-qa.py`)

Validates end-to-end readiness of the automated Instagram Reels pipeline:
  1. Queue inventory in `data/posting_queue.json`: counts `posted`, `pending`, and `failed`
     Reels and enforces at least 5 `pending` Reels remain (with 0 `failed`).
  2. Next 5 `pending` Reels inspection:
     - Non-empty caption
     - Includes exact Edinburgh shop details (`138 Rose Street, EH2 3JD` and `+44 131 531 7293`)
     - Public Cloudflare R2 MP4 URL returns HTTP 200
  3. Meta Graph API token health check:
     - `GET https://graph.facebook.com/v27.0/{IG_USER_ID}?fields=username` returns HTTP 200
       for `fonetech.edinburgh`
  4. Publisher configuration check:
     - Confirms `thumb_offset: 2000` (DEFAULT_THUMB_OFFSET_MS = 2000) and Graph API v27.0
       are configured in `scripts/publish-reels.py`.

Writes a Markdown report to stdout and `$GITHUB_STEP_SUMMARY` (when running in GitHub Actions)
and exits with a non-zero exit code (1) if any check fails.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT_DIR / "data" / "posting_queue.json"
PUBLISH_SCRIPT_PATH = ROOT_DIR / "scripts" / "publish-reels.py"
GRAPH_API_BASE = "https://graph.facebook.com/v27.0"
EXPECTED_IG_USERNAME = "fonetech.edinburgh"
REQUIRED_ADDRESS = "138 Rose Street, EH2 3JD"
REQUIRED_PHONE = "+44 131 531 7293"
MIN_PENDING_REELS = 5


def load_dotenv_file(dotenv_path: Path) -> None:
    if not dotenv_path.exists():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def redact_secrets(text: str, secrets_to_hide: list[str]) -> str:
    cleaned = text
    for secret in secrets_to_hide:
        if secret:
            cleaned = cleaned.replace(secret, "<REDACTED>")
    cleaned = re.sub(r"access_token=[^&\s\"']+", "access_token=<REDACTED>", cleaned)
    return cleaned


def check_r2_url(url: str, timeout: int = 20) -> tuple[bool, int | str]:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; FoneTechDailyQA/1.0)"}
    req = urllib.request.Request(url, method="HEAD", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = getattr(resp, "status", None) or resp.getcode()
            return (code == 200, int(code))
    except urllib.error.HTTPError as exc:
        if exc.code == 405:
            # Fallback to 1-byte ranged GET if HEAD is disallowed
            get_headers = {**headers, "Range": "bytes=0-0"}
            get_req = urllib.request.Request(url, method="GET", headers=get_headers)
            try:
                with urllib.request.urlopen(get_req, timeout=timeout) as resp:
                    code = getattr(resp, "status", None) or resp.getcode()
                    return (code in (200, 206), int(code))
            except Exception as inner_exc:
                return (False, str(inner_exc))
        return (False, f"HTTP {exc.code}")
    except Exception as exc:
        return (False, str(exc))


def check_meta_token(ig_user_id: str, ig_access_token: str) -> tuple[bool, str]:
    if not ig_user_id or not ig_access_token:
        missing = []
        if not ig_user_id:
            missing.append("IG_USER_ID")
        if not ig_access_token:
            missing.append("IG_ACCESS_TOKEN")
        return (False, f"Missing environment variable(s): {', '.join(missing)}")

    query = urllib.parse.urlencode(
        {"fields": "username", "access_token": ig_access_token}
    )
    url = f"{GRAPH_API_BASE}/{ig_user_id}?{query}"
    req = urllib.request.Request(
        url,
        method="GET",
        headers={"User-Agent": "FoneTechDailyQA/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            code = getattr(resp, "status", None) or resp.getcode()
            payload = json.loads(resp.read().decode("utf-8"))
            username = payload.get("username", "")
            if code == 200 and username == EXPECTED_IG_USERNAME:
                return (True, f"HTTP 200 OK (username=`{username}`, id=`{ig_user_id}`)")
            return (
                False,
                f"HTTP {code} unexpected username `{username}` (expected `{EXPECTED_IG_USERNAME}`)",
            )
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        safe_body = redact_secrets(body, [ig_access_token])
        return (False, f"HTTP {exc.code}: {safe_body[:240]}")
    except Exception as exc:
        safe_err = redact_secrets(str(exc), [ig_access_token])
        return (False, f"Request failed: {safe_err}")


def check_publish_script(script_path: Path) -> tuple[bool, str]:
    if not script_path.exists():
        return (False, f"Missing file: {script_path}")
    source = script_path.read_text(encoding="utf-8")
    has_graph_v27 = "https://graph.facebook.com/v27.0" in source
    has_thumb_key = '"thumb_offset"' in source or "'thumb_offset'" in source
    has_thumb_2000 = bool(
        re.search(r"DEFAULT_THUMB_OFFSET_MS\s*=\s*2000", source)
        or re.search(r"[\"']thumb_offset[\"']\s*:\s*2000", source)
    )
    if has_graph_v27 and has_thumb_key and has_thumb_2000:
        return (
            True,
            "`https://graph.facebook.com/v27.0` + `thumb_offset: 2000` verified in `scripts/publish-reels.py`",
        )
    issues = []
    if not has_graph_v27:
        issues.append("missing Graph API v27.0 base URL")
    if not (has_thumb_key and has_thumb_2000):
        issues.append("missing `thumb_offset: 2000`")
    return (False, "; ".join(issues))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    load_dotenv_file(ROOT_DIR / ".env")
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    failures: list[str] = []

    # 1. Queue counts
    if not QUEUE_PATH.exists():
        print(f"FATAL: Posting queue missing at {QUEUE_PATH}", file=sys.stderr)
        return 1

    queue: list[dict[str, Any]] = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    posted_reels = [r for r in queue if r.get("status") == "posted"]
    pending_reels = [r for r in queue if r.get("status") == "pending"]
    failed_reels = [r for r in queue if r.get("status") == "failed"]

    if len(pending_reels) < MIN_PENDING_REELS:
        failures.append(
            f"Queue low: only {len(pending_reels)} 'pending' Reels remain (minimum required: {MIN_PENDING_REELS})."
        )
    if len(failed_reels) > 0:
        failed_ids = ", ".join(str(r.get("id")) for r in failed_reels)
        failures.append(f"Queue contains {len(failed_reels)} 'failed' Reel(s): {failed_ids}.")

    # 2. Next 5 pending Reels checks
    upcoming = pending_reels[:MIN_PENDING_REELS]
    upcoming_rows: list[str] = []
    for item in upcoming:
        rid = str(item.get("id", "unknown"))
        caption = str(item.get("caption") or "").strip()
        public_url = str(item.get("publicUrl") or "").strip()

        caption_ok = len(caption) > 0
        address_ok = REQUIRED_ADDRESS in caption
        phone_ok = REQUIRED_PHONE in caption
        details_ok = caption_ok and address_ok and phone_ok

        if not caption_ok:
            failures.append(f"{rid}: empty caption.")
        if not address_ok:
            failures.append(f"{rid}: caption missing `{REQUIRED_ADDRESS}`.")
        if not phone_ok:
            failures.append(f"{rid}: caption missing `{REQUIRED_PHONE}`.")

        if not public_url.startswith("https://"):
            r2_ok, r2_status = False, "MISSING_URL"
            failures.append(f"{rid}: missing/invalid Cloudflare R2 `publicUrl`.")
        else:
            r2_ok, r2_status = check_r2_url(public_url)
            if not r2_ok:
                failures.append(f"{rid}: R2 URL check failed ({r2_status}) for {public_url}")

        upcoming_rows.append(
            f"| `{rid}` | `{item.get('audioMode', '-')}` | "
            f"{'PASS' if caption_ok else 'FAIL'} | "
            f"{'PASS' if (address_ok and phone_ok) else 'FAIL'} | "
            f"{'PASS' if r2_ok else 'FAIL'} (`{r2_status}`) |"
        )

    # 3. Meta Graph API token health check
    ig_user_id = os.environ.get("IG_USER_ID", "").strip()
    ig_access_token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    token_ok, token_detail = check_meta_token(ig_user_id, ig_access_token)
    if not token_ok:
        failures.append(f"Meta Graph API token check failed: {token_detail}")

    # 4. publish-reels.py thumb_offset: 2000 check
    script_ok, script_detail = check_publish_script(PUBLISH_SCRIPT_PATH)
    if not script_ok:
        failures.append(f"Publisher config check failed: {script_detail}")

    overall_pass = len(failures) == 0
    verdict = "PASS" if overall_pass else "FAIL"

    lines: list[str] = [
        f"## Fone Tech Edinburgh — Daily Reels QA Report: **{verdict}**",
        f"_Generated: {now_str}_",
        "",
        "### 1. Queue Summary (`data/posting_queue.json`)",
        "| Metric | Count | Requirement | Status |",
        "| :--- | :---: | :--- | :---: |",
        f"| **Posted** | {len(posted_reels)} | — | INFO |",
        f"| **Pending** | {len(pending_reels)} | `>= {MIN_PENDING_REELS}` | {'PASS' if len(pending_reels) >= MIN_PENDING_REELS else 'FAIL'} |",
        f"| **Failed** | {len(failed_reels)} | `== 0` | {'PASS' if len(failed_reels) == 0 else 'FAIL'} |",
        f"| **Total** | {len(queue)} | `50` | {'PASS' if len(queue) == 50 else 'INFO'} |",
        "",
        f"### 2. Next {len(upcoming)} Pending Reels Readiness (Captions, Shop Details & Cloudflare R2 HTTP 200)",
        "| Reel ID | Audio Mode | Non-Empty Caption | Edinburgh Details (`138 Rose Street` + `+44 131 531 7293`) | Cloudflare R2 HTTP 200 |",
        "| :--- | :--- | :---: | :---: | :---: |",
        *upcoming_rows,
        "",
        "### 3. API & Publisher Config Health",
        "| Check | Result | Detail |",
        "| :--- | :---: | :--- |",
        f"| Meta Graph API v27.0 Token (`{EXPECTED_IG_USERNAME}`) | {'PASS' if token_ok else 'FAIL'} | {token_detail} |",
        f"| `scripts/publish-reels.py` (`thumb_offset: 2000`) | {'PASS' if script_ok else 'FAIL'} | {script_detail} |",
    ]

    if failures:
        lines.extend(
            [
                "",
                "### Failures Detected",
                *[f"- **FAIL:** {msg}" for msg in failures],
            ]
        )

    report_md = "\n".join(lines) + "\n"
    print(report_md)

    step_summary_path = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if step_summary_path:
        Path(step_summary_path).parent.mkdir(parents=True, exist_ok=True)
        with open(step_summary_path, "a", encoding="utf-8") as fh:
            fh.write(report_md)

    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())

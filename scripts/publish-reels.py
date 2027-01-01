#!/usr/bin/env python3
"""
Fone Tech Edinburgh — Queue-Driven Instagram Graph API Reels Publisher

Reads `data/posting_queue.json`, automatically picks the next `"pending"` Reel(s)
(default `--count=1`), publishes via Instagram Graph API v21.0:
  1. Creates a REELS media container (`POST /{ig_user_id}/media` with `media_type=REELS`)
  2. Polls container processing status until `FINISHED`
  3. Publishes the container (`POST /{ig_user_id}/media_publish`)
  4. Marks the Reel `"status": "posted"` in `data/posting_queue.json` with
     `igMediaId` and `postedAt` (and mirrors into `data/published_reels.json`)
     so it is never posted twice.

Supports `--dry-run` for local verification without mutating the queue or calling Meta.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
GRAPH_API_BASE = "https://graph.facebook.com/v27.0"
DEFAULT_THUMB_OFFSET_MS = 2000
DEFAULT_QUEUE_PATH = ROOT_DIR / "data" / "posting_queue.json"
DEFAULT_PUBLISHED_LOG = ROOT_DIR / "data" / "published_reels.json"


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


def graph_request(
    method: str, url: str, params: dict[str, Any] | None = None
) -> dict[str, Any]:
    encoded = urllib.parse.urlencode(params or {})
    if method.upper() == "GET":
        full_url = f"{url}?{encoded}" if encoded else url
        req = urllib.request.Request(full_url, method="GET")
    else:
        req = urllib.request.Request(
            url,
            data=encoded.encode("utf-8"),
            method=method.upper(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Graph API HTTP {exc.code}: {err_body}") from exc


def wait_for_container(
    creation_id: str,
    access_token: str,
    poll_interval: int = 5,
    timeout_sec: int = 180,
) -> None:
    deadline = time.time() + timeout_sec
    status_url = f"{GRAPH_API_BASE}/{creation_id}"
    while time.time() < deadline:
        res = graph_request(
            "GET",
            status_url,
            {"fields": "status_code,status", "access_token": access_token},
        )
        code = res.get("status_code", "UNKNOWN")
        if code == "FINISHED":
            return
        if code in {"ERROR", "EXPIRED"}:
            raise RuntimeError(f"Container {creation_id} failed: {res}")
        print(f"    Container {creation_id} status={code}, waiting {poll_interval}s...")
        time.sleep(poll_interval)
    raise TimeoutError(
        f"Timed out after {timeout_sec}s waiting for container {creation_id}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Publish the next pending Fone Tech Edinburgh Reel(s) from data/posting_queue.json"
    )
    parser.add_argument(
        "--count",
        "--limit",
        dest="count",
        type=int,
        default=1,
        help="Number of next 'pending' Reels to publish from the queue (default: 1)",
    )
    parser.add_argument(
        "--due-only",
        action="store_true",
        help="Only publish pending Reel(s) whose scheduledAtIso <= current UTC time (safe for backup cron ticks)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the next pending Reel, caption, hashtags, and Graph API calls without posting",
    )
    parser.add_argument(
        "--id",
        dest="reel_id",
        default=None,
        help="Optional specific Reel ID override (e.g. --id=reel_01)",
    )
    parser.add_argument(
        "--thumb-offset",
        type=int,
        default=DEFAULT_THUMB_OFFSET_MS,
        help="Cover thumbnail offset in milliseconds for IG Reels container (default: 2000)",
    )
    parser.add_argument(
        "--queue",
        type=Path,
        default=DEFAULT_QUEUE_PATH,
        help="Path to posting_queue.json (default: data/posting_queue.json)",
    )
    parser.add_argument(
        "--published-log",
        type=Path,
        default=DEFAULT_PUBLISHED_LOG,
        help="Path to published_reels.json mirror (default: data/published_reels.json)",
    )
    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    load_dotenv_file(ROOT_DIR / ".env")
    args = parse_args()

    if args.count <= 0:
        print("ERROR: --count must be >= 1.", file=sys.stderr)
        return 1

    if not args.queue.exists():
        print(f"ERROR: Posting queue file not found: {args.queue}", file=sys.stderr)
        return 1

    queue: list[dict[str, Any]] = json.loads(args.queue.read_text(encoding="utf-8"))
    published_map: dict[str, Any] = {}
    if args.published_log.exists():
        published_map = json.loads(args.published_log.read_text(encoding="utf-8"))

    ig_user_id = os.environ.get("IG_USER_ID", "").strip()
    ig_access_token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    fallback_base_url = (
        os.environ.get("R2_PUBLIC_BASE_URL", "").strip()
        or os.environ.get("PUBLIC_VIDEO_BASE_URL", "").strip()
        or "https://<R2_PUBLIC_BASE_URL>"
    ).rstrip("/")

    if not args.dry_run and (not ig_user_id or not ig_access_token):
        print(
            "ERROR: IG_USER_ID and IG_ACCESS_TOKEN must be set in .env for live publishing "
            "(pass --dry-run to verify queue selection locally).",
            file=sys.stderr,
        )
        return 1

    pending_items = [item for item in queue if item.get("status") == "pending"]
    pending_total = len(pending_items)
    posted_total = sum(1 for item in queue if item.get("status") == "posted")
    now_utc = datetime.now(timezone.utc)

    if args.reel_id:
        selected = [item for item in queue if item["id"] == args.reel_id]
        if not selected:
            print(f"ERROR: Reel '{args.reel_id}' not found in {args.queue}", file=sys.stderr)
            return 1
    elif args.due_only:
        due_items: list[dict[str, Any]] = []
        for item in pending_items:
            iso_str = item.get("scheduledAtIso")
            if not iso_str:
                due_items.append(item)
                continue
            sched_dt = datetime.fromisoformat(iso_str)
            if sched_dt.tzinfo is None:
                sched_dt = sched_dt.replace(tzinfo=timezone.utc)
            if sched_dt <= now_utc:
                due_items.append(item)

        if not due_items:
            next_info = (
                f"{pending_items[0]['id']} @ {pending_items[0].get('scheduledAtIso')}"
                if pending_items
                else "none remaining"
            )
            print(
                f"[DUE-CHECK] No pending Reel is due yet at {now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')} "
                f"(next scheduled: {next_info}). Exiting cleanly."
            )
            return 0
        selected = due_items[: args.count]
    else:
        selected = pending_items[: args.count]

    if not selected:
        print(
            f"Queue complete: 0 'pending' Reels remaining ({posted_total}/{len(queue)} already posted)."
        )
        return 0

    mode_banner = "DRY RUN (queue unchanged)" if args.dry_run else "LIVE PUBLISH"
    print("============================================================")
    print(f"Fone Tech Edinburgh — Queue Reels Publisher [{mode_banner}]")
    print(
        f"Queue status : {pending_total} pending | {posted_total} posted | {len(queue)} total"
    )
    print(f"Picking next : {len(selected)} Reel(s) (--count={args.count})")
    print("============================================================")

    for idx, entry in enumerate(selected, start=1):
        rid = entry["id"]
        file_name = entry.get("fileName") or f"{rid}.mp4"
        local_mp4 = ROOT_DIR / entry.get("filePath", f"output/{file_name}")
        public_url = entry.get("publicUrl")
        resolved_video_url = public_url or f"{fallback_base_url}/{file_name}"
        local_size = (
            f"{local_mp4.stat().st_size / (1024 * 1024):.2f} MB"
            if local_mp4.exists()
            else ("hosted on Cloudflare R2" if public_url else "MISSING LOCAL FILE")
        )

        print(
            f"\n[{idx}/{len(selected)}] {rid} ({file_name}) | "
            f"status={entry.get('status')} | audioMode={entry.get('audioMode')} | "
            f"hookAngle={entry.get('hookAngle')}"
        )
        print(f"  Slot       : {entry.get('scheduledSlot', 'Unscheduled')}")
        print(f"  Local MP4  : {local_mp4} ({local_size})")
        print(
            f"  Public URL : {resolved_video_url}"
            + (" (pending R2 upload)" if not public_url else "")
        )
        print(f"  Hashtags   : {' '.join(entry.get('hashtags', []))}")
        print("  Caption    :")
        for line in entry["caption"].splitlines():
            print(f"    {line}")

        container_payload: dict[str, Any] = {
            "media_type": "REELS",
            "video_url": resolved_video_url,
            "caption": entry["caption"],
            "share_to_feed": "true",
            "thumb_offset": args.thumb_offset,
        }

        if args.dry_run:
            target_uid = ig_user_id or "<IG_USER_ID>"
            print(f"\n  [DRY-RUN] 1. POST {GRAPH_API_BASE}/{target_uid}/media")
            print("               Exact Graph API Container Payload:")
            for p_line in json.dumps(
                {**container_payload, "access_token": "<REDACTED>"},
                indent=2,
                ensure_ascii=False,
            ).splitlines():
                print(f"                 {p_line}")
            print(
                f"  [DRY-RUN] 2. GET  {GRAPH_API_BASE}/<CREATION_ID>?fields=status_code,status (poll until FINISHED)"
            )
            print(
                f"  [DRY-RUN] 3. POST {GRAPH_API_BASE}/{target_uid}/media_publish (creation_id=<CREATION_ID>)"
            )
            print(
                f"  [DRY-RUN] 4. Mark {rid} -> status='posted', igMediaId='<IG_MEDIA_ID>', postedAt='<ISO8601>'"
            )
            continue

        if not public_url or not str(public_url).startswith("https://"):
            print(
                f"ERROR: {rid} has publicUrl={public_url!r} in {args.queue}. "
                f"Run `python scripts/upload-to-r2.py` first so Instagram Graph API can fetch the MP4.",
                file=sys.stderr,
            )
            return 1

        # Step 1: Create REELS container (including thumb_offset=2000)
        print(
            f"  Sending container POST {GRAPH_API_BASE}/{ig_user_id}/media "
            f"(media_type=REELS, share_to_feed=true, thumb_offset={args.thumb_offset})..."
        )
        create_res = graph_request(
            "POST",
            f"{GRAPH_API_BASE}/{ig_user_id}/media",
            {
                **container_payload,
                "access_token": ig_access_token,
            },
        )
        creation_id = create_res["id"]
        print(f"  Created IG container: {creation_id}")

        # Step 2: Poll processing status
        wait_for_container(creation_id, ig_access_token)

        # Step 3: Publish media container
        pub_res = graph_request(
            "POST",
            f"{GRAPH_API_BASE}/{ig_user_id}/media_publish",
            {"creation_id": creation_id, "access_token": ig_access_token},
        )
        ig_media_id = str(pub_res["id"])

        # Step 4: Fetch permalink & timestamp
        meta_res = graph_request(
            "GET",
            f"{GRAPH_API_BASE}/{ig_media_id}",
            {"fields": "id,permalink,timestamp", "access_token": ig_access_token},
        )
        permalink = meta_res.get("permalink", "")
        posted_at = meta_res.get("timestamp") or datetime.now(timezone.utc).isoformat()
        print(f"  Published IG Reel! igMediaId={ig_media_id} | {permalink}")

        # Step 5: Persist queue state immediately so this Reel is never posted twice
        entry["status"] = "posted"
        entry["igMediaId"] = ig_media_id
        entry["postedAt"] = posted_at
        entry["permalink"] = permalink

        args.queue.write_text(
            json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        published_map[rid] = {
            "reel_id": rid,
            "ig_media_id": ig_media_id,
            "creation_id": creation_id,
            "audioMode": entry.get("audioMode"),
            "service": entry.get("service"),
            "hookAngle": entry.get("hookAngle"),
            "theme": entry.get("theme"),
            "permalink": permalink,
            "published_at": posted_at,
        }
        args.published_log.parent.mkdir(parents=True, exist_ok=True)
        args.published_log.write_text(
            json.dumps(published_map, indent=2) + "\n", encoding="utf-8"
        )

    print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

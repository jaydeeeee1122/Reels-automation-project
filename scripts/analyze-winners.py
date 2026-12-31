#!/usr/bin/env python3
"""
Fone Tech Edinburgh — Instagram Reels Analytics & Winner Scorer

Fetches Instagram Graph API Reels insights (or generates deterministic benchmark
insights in `--demo` mode), exports `data/insights_latest.csv`, and ranks winning
Reels, `audioMode` (`male_vo` vs `female_vo` vs `music_only`), `hookAngle`,
services, and themes using a weighted composite score of:
  - Average Watch Time (40%)
  - Share Rate (35%)
  - Save Rate (25%)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
GRAPH_API_BASE = "https://graph.facebook.com/v27.0"
DEFAULT_REEL_DURATION_SEC = 15.0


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


def graph_get(url: str, params: dict[str, Any]) -> dict[str, Any]:
    query = urllib.parse.urlencode(params)
    req = urllib.request.Request(f"{url}?{query}", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Graph API HTTP {exc.code}: {body}") from exc


def fetch_media_insights(ig_media_id: str, access_token: str) -> dict[str, float]:
    metrics_candidates = [
        "views,reach,saved,shares,ig_reels_avg_watch_time,ig_reels_video_view_total_time",
        "plays,reach,saved,shares,ig_reels_avg_watch_time,ig_reels_video_view_total_time",
        "reach,saved,shares",
    ]
    raw_data: list[dict[str, Any]] = []
    for metric_list in metrics_candidates:
        try:
            res = graph_get(
                f"{GRAPH_API_BASE}/{ig_media_id}/insights",
                {"metric": metric_list, "access_token": access_token},
            )
            raw_data = res.get("data", [])
            break
        except RuntimeError:
            continue

    parsed: dict[str, float] = {}
    for entry in raw_data:
        name = entry.get("name", "")
        values = entry.get("values", [{}])
        val = values[0].get("value", 0) if values else 0
        if isinstance(val, (int, float)):
            parsed[name] = float(val)

    views = parsed.get("views", parsed.get("plays", 0.0))
    reach = parsed.get("reach", views)
    avg_watch_ms = parsed.get("ig_reels_avg_watch_time", 0.0)
    avg_watch_sec = avg_watch_ms / 1000.0 if avg_watch_ms > 100 else avg_watch_ms

    return {
        "views": views,
        "reach": max(reach, 1.0),
        "saves": parsed.get("saved", 0.0),
        "shares": parsed.get("shares", 0.0),
        "avg_watch_time_sec": round(avg_watch_sec, 2),
        "total_watch_time_sec": round(
            parsed.get("ig_reels_video_view_total_time", 0.0) / 1000.0, 1
        ),
    }


def resolve_clip_duration_sec(batch_item: dict[str, Any]) -> float:
    frames = batch_item.get("durationInFrames")
    if isinstance(frames, (int, float)) and frames > 0:
        return round(float(frames) / 30.0, 2)
    if batch_item.get("audioMode") == "music_only":
        return 10.0
    return DEFAULT_REEL_DURATION_SEC


def fetch_live_records(
    ig_user_id: str,
    access_token: str,
    published_map: dict[str, Any],
    batch_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    media_by_ig_id = {
        str(v.get("ig_media_id")): v
        for v in published_map.values()
        if v.get("ig_media_id")
    }

    res = graph_get(
        f"{GRAPH_API_BASE}/{ig_user_id}/media",
        {
            "fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count",
            "limit": 50,
            "access_token": access_token,
        },
    )

    records: list[dict[str, Any]] = []
    for media in res.get("data", []):
        if media.get("media_product_type") not in {"REELS", None} and media.get(
            "media_type"
        ) != "VIDEO":
            continue

        ig_id = str(media["id"])
        linked = media_by_ig_id.get(ig_id, {})
        reel_id = linked.get("reel_id", f"ig_{ig_id[-6:]}")
        batch_item = batch_by_id.get(reel_id, {})

        insights = fetch_media_insights(ig_id, access_token)
        clip_dur = resolve_clip_duration_sec(batch_item)

        records.append(
            {
                "reel_id": reel_id,
                "ig_media_id": ig_id,
                "service": linked.get("service")
                or batch_item.get("service", "Unknown"),
                "audio_mode": linked.get("audioMode")
                or batch_item.get("audioMode", "unknown"),
                "hook_angle": linked.get("hookAngle")
                or batch_item.get("hookAngle", "unknown"),
                "theme": linked.get("theme") or batch_item.get("theme", "unknown"),
                "clip_duration_sec": clip_dur,
                "hook_text": linked.get("hookText")
                or batch_item.get("hookText")
                or (
                    media.get("caption", "").splitlines()[0][:80]
                    if media.get("caption")
                    else ""
                ),
                "published_at": media.get("timestamp", ""),
                "permalink": media.get("permalink", ""),
                "views": int(insights["views"]),
                "reach": int(insights["reach"]),
                "likes": int(media.get("like_count", 0)),
                "comments": int(media.get("comments_count", 0)),
                "shares": int(insights["shares"]),
                "saves": int(insights["saves"]),
                "avg_watch_time_sec": insights["avg_watch_time_sec"],
            }
        )
    return records


def generate_demo_records(
    batch: list[dict[str, Any]], sample_size: int = 50
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for item in batch[:sample_size]:
        digest = hashlib.sha256(item["id"].encode("utf-8")).digest()
        reach = 1400 + (digest[0] * 18)
        audio_mode = item.get("audioMode", "male_vo")
        clip_dur = resolve_clip_duration_sec(item)

        # Short 10s music_only clips often generate high replay ratios, while VO clips hold longer raw seconds
        replay_boost = 1.32 if audio_mode == "music_only" else 1.18
        views = int(reach * (replay_boost + (digest[1] % 35) / 100.0))
        if audio_mode == "music_only":
            avg_watch = round(7.2 + (digest[2] % 56) / 10.0, 2)  # 7.2s..12.7s on 10s clip (replays!)
        else:
            avg_watch = round(9.0 + (digest[2] % 95) / 10.0, 2)  # 9.0s..18.4s on ~22s VO clip

        shares = int(reach * (0.005 + (digest[3] % 28) / 1000.0))
        saves = int(reach * (0.007 + (digest[4] % 32) / 1000.0))
        likes = int(reach * (0.03 + (digest[5] % 45) / 1000.0))
        comments = int(reach * (0.002 + (digest[6] % 9) / 1000.0))

        records.append(
            {
                "reel_id": item["id"],
                "ig_media_id": f"demo_{item['id']}",
                "service": item["service"],
                "audio_mode": audio_mode,
                "hook_angle": item["hookAngle"],
                "theme": item["theme"],
                "clip_duration_sec": clip_dur,
                "hook_text": item["hookText"],
                "published_at": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "permalink": f"https://www.instagram.com/reel/{item['id']}/",
                "views": views,
                "reach": reach,
                "likes": likes,
                "comments": comments,
                "shares": shares,
                "saves": saves,
                "avg_watch_time_sec": avg_watch,
            }
        )
    return records


def score_and_rank(
    records: list[dict[str, Any]],
    w_watch: float = 0.40,
    w_share: float = 0.35,
    w_save: float = 0.25,
) -> list[dict[str, Any]]:
    if not records:
        return []

    for r in records:
        denom = max(r["reach"], 1)
        clip_dur = max(float(r.get("clip_duration_sec", DEFAULT_REEL_DURATION_SEC)), 1.0)
        r["watch_time_pct"] = round((r["avg_watch_time_sec"] / clip_dur) * 100.0, 2)
        r["share_rate_pct"] = round((r["shares"] / denom) * 100.0, 3)
        r["save_rate_pct"] = round((r["saves"] / denom) * 100.0, 3)

    max_watch = max((r["avg_watch_time_sec"] for r in records), default=1.0) or 1.0
    max_share = max((r["share_rate_pct"] for r in records), default=1.0) or 1.0
    max_save = max((r["save_rate_pct"] for r in records), default=1.0) or 1.0

    for r in records:
        norm_watch = min(r["avg_watch_time_sec"] / max_watch, 1.0)
        norm_share = min(r["share_rate_pct"] / max_share, 1.0)
        norm_save = min(r["save_rate_pct"] / max_save, 1.0)

        score = (
            norm_watch * w_watch + norm_share * w_share + norm_save * w_save
        ) * 100.0
        r["winner_score"] = round(score, 2)

    ranked = sorted(records, key=lambda x: x["winner_score"], reverse=True)
    n = len(ranked)
    for idx, r in enumerate(ranked, start=1):
        r["rank"] = idx
        if idx <= max(1, round(n * 0.2)) or r["winner_score"] >= 80.0:
            r["tier"] = "WINNER"
        elif r["winner_score"] >= 55.0:
            r["tier"] = "PROMISING"
        else:
            r["tier"] = "ITERATE"

    return ranked


def summarize_dimension_rich(
    ranked: list[dict[str, Any]], key: str
) -> list[dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in ranked:
        buckets[str(r[key])].append(r)

    summary: list[dict[str, Any]] = []
    for name, rows in buckets.items():
        cnt = len(rows)
        summary.append(
            {
                "name": name,
                "count": cnt,
                "avg_score": round(sum(float(x["winner_score"]) for x in rows) / cnt, 2),
                "avg_watch_sec": round(
                    sum(float(x["avg_watch_time_sec"]) for x in rows) / cnt, 2
                ),
                "avg_watch_pct": round(
                    sum(float(x["watch_time_pct"]) for x in rows) / cnt, 1
                ),
                "avg_share_pct": round(
                    sum(float(x["share_rate_pct"]) for x in rows) / cnt, 3
                ),
                "avg_save_pct": round(
                    sum(float(x["save_rate_pct"]) for x in rows) / cnt, 3
                ),
            }
        )
    return sorted(summary, key=lambda x: x["avg_score"], reverse=True)


def write_csv(ranked: list[dict[str, Any]], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "rank",
        "tier",
        "winner_score",
        "reel_id",
        "ig_media_id",
        "audio_mode",
        "service",
        "hook_angle",
        "theme",
        "clip_duration_sec",
        "avg_watch_time_sec",
        "watch_time_pct",
        "share_rate_pct",
        "save_rate_pct",
        "views",
        "reach",
        "shares",
        "saves",
        "likes",
        "comments",
        "hook_text",
        "permalink",
        "published_at",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in ranked:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export IG Reels insights to data/insights_latest.csv and score winners"
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run with deterministic sample insights when Graph API credentials are not configured",
    )
    parser.add_argument(
        "--demo-count",
        type=int,
        default=50,
        help="Number of batch Reels to simulate in --demo mode (default: 50)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT_DIR / "data" / "insights_latest.csv",
        help="Output CSV path (default: data/insights_latest.csv)",
    )
    parser.add_argument(
        "--batch",
        type=Path,
        default=ROOT_DIR / "data" / "reels_batch_1.json",
        help="Path to Reels batch JSON (default: data/reels_batch_1.json)",
    )
    parser.add_argument(
        "--published-log",
        type=Path,
        default=ROOT_DIR / "data" / "published_reels.json",
        help="Path to published Reels map (default: data/published_reels.json)",
    )
    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    load_dotenv_file(ROOT_DIR / ".env")
    args = parse_args()

    batch: list[dict[str, Any]] = []
    if args.batch.exists():
        batch = json.loads(args.batch.read_text(encoding="utf-8"))
    batch_by_id = {item["id"]: item for item in batch}

    published_map: dict[str, Any] = {}
    if args.published_log.exists():
        published_map = json.loads(args.published_log.read_text(encoding="utf-8"))

    # Also merge any "posted" entries from data/posting_queue.json
    queue_path = ROOT_DIR / "data" / "posting_queue.json"
    if queue_path.exists():
        for q_item in json.loads(queue_path.read_text(encoding="utf-8")):
            if q_item.get("status") == "posted" and q_item.get("igMediaId"):
                published_map.setdefault(
                    q_item["id"],
                    {
                        "reel_id": q_item["id"],
                        "ig_media_id": q_item["igMediaId"],
                        "audioMode": q_item.get("audioMode"),
                        "service": q_item.get("service"),
                        "hookAngle": q_item.get("hookAngle"),
                        "theme": q_item.get("theme"),
                        "published_at": q_item.get("postedAt"),
                    },
                )

    ig_user_id = os.environ.get("IG_USER_ID", "").strip()
    ig_access_token = os.environ.get("IG_ACCESS_TOKEN", "").strip()

    if args.demo or not (ig_user_id and ig_access_token):
        if not args.demo:
            print(
                "NOTE: IG_USER_ID / IG_ACCESS_TOKEN not configured; falling back to "
                "deterministic benchmark simulation so data/insights_latest.csv can be inspected."
            )
        records = generate_demo_records(batch, sample_size=args.demo_count)
        source_mode = "DEMO BENCHMARK"
    else:
        records = fetch_live_records(
            ig_user_id, ig_access_token, published_map, batch_by_id
        )
        source_mode = "LIVE INSTAGRAM GRAPH API"

    ranked = score_and_rank(records)
    write_csv(ranked, args.out)

    print("============================================================")
    print(f"Fone Tech Edinburgh — Reels Winner Analysis [{source_mode}]")
    print(f"Exported {len(ranked)} rows -> {args.out}")
    print("Weights: Watch Time 40% | Share Rate 35% | Save Rate 25%")
    print("============================================================\n")

    print("TOP 5 WINNING REELS:")
    for row in ranked[:5]:
        print(
            f"  #{row['rank']} [{row['tier']}] Score={row['winner_score']:.1f} | "
            f"{row['reel_id']} ({row['audio_mode']} | {row['service']} | {row['hook_angle']}) | "
            f"Watch={row['avg_watch_time_sec']}s ({row['watch_time_pct']}%), "
            f"Share={row['share_rate_pct']}%, Save={row['save_rate_pct']}%"
        )

    print("\nAUDIO MODE LEADERBOARD (male_vo vs female_vo vs music_only):")
    for s in summarize_dimension_rich(ranked, "audio_mode"):
        print(
            f"  - {s['name']:<12} avg_score={s['avg_score']:>5.1f} | "
            f"watch={s['avg_watch_sec']:>5.2f}s ({s['avg_watch_pct']:>5.1f}%) | "
            f"saves={s['avg_save_pct']:.3f}% | shares={s['avg_share_pct']:.3f}% (n={s['count']})"
        )

    print("\nHOOK ANGLE LEADERBOARD:")
    for s in summarize_dimension_rich(ranked, "hook_angle"):
        print(
            f"  - {s['name']:<16} avg_score={s['avg_score']:>5.1f} | "
            f"watch={s['avg_watch_sec']:>5.2f}s | "
            f"saves={s['avg_save_pct']:.3f}% | shares={s['avg_share_pct']:.3f}% (n={s['count']})"
        )

    print("\nSERVICE LEADERBOARD:")
    for s in summarize_dimension_rich(ranked, "service"):
        print(f"  - {s['name']:<25} avg_score={s['avg_score']:>5.1f} (n={s['count']})")

    print("\nTHEME LEADERBOARD:")
    for s in summarize_dimension_rich(ranked, "theme"):
        print(f"  - {s['name']:<16} avg_score={s['avg_score']:>5.1f} (n={s['count']})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

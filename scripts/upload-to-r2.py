#!/usr/bin/env python3
"""
Fone Tech Edinburgh — Cloudflare R2 Video Uploader (`boto3`)

Uploads all 50 rendered MP4s (`output/reel_01.mp4` ... `output/reel_50.mp4`) to a
Cloudflare R2 bucket via the S3-compatible API and writes each resulting
`publicUrl` back into `data/posting_queue.json`.

Required `.env` variables:
  - R2_ENDPOINT_URL       (e.g. https://<account_id>.r2.cloudflarestorage.com)
  - R2_ACCESS_KEY_ID
  - R2_SECRET_ACCESS_KEY
  - R2_BUCKET_NAME
  - R2_PUBLIC_BASE_URL    (e.g. https://pub-xxxx.r2.dev or custom media domain)
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_QUEUE = ROOT_DIR / "data" / "posting_queue.json"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "output"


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


def build_r2_client(endpoint_url: str, access_key: str, secret_key: str):
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="auto",
        config=Config(signature_version="s3v4"),
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Upload rendered Fone Tech Edinburgh MP4s to Cloudflare R2"
    )
    parser.add_argument(
        "--queue",
        type=Path,
        default=DEFAULT_QUEUE,
        help="Path to posting_queue.json (default: data/posting_queue.json)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory containing rendered MP4s (default: output/)",
    )
    parser.add_argument(
        "--prefix",
        default="",
        help="Optional R2 key prefix/folder (e.g. 'reels' -> reels/reel_01.mp4)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Upload at most N videos in this run",
    )
    parser.add_argument(
        "--id",
        dest="reel_id",
        default=None,
        help="Upload a single specific Reel ID (e.g. --id=reel_01)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-upload even if entry already has a non-null publicUrl",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Concurrent R2 upload threads (default: 4)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview R2 object keys and public URLs without uploading or modifying posting_queue.json",
    )
    return parser.parse_args()


def main() -> int:
    load_dotenv_file(ROOT_DIR / ".env")
    args = parse_args()

    if not args.queue.exists():
        print(f"ERROR: Posting queue not found: {args.queue}", file=sys.stderr)
        return 1

    queue: list[dict[str, Any]] = json.loads(args.queue.read_text(encoding="utf-8"))

    endpoint_url = os.environ.get("R2_ENDPOINT_URL", "").strip()
    access_key = os.environ.get("R2_ACCESS_KEY_ID", "").strip()
    secret_key = os.environ.get("R2_SECRET_ACCESS_KEY", "").strip()
    bucket_name = os.environ.get("R2_BUCKET_NAME", "").strip()
    public_base_url = (
        os.environ.get("R2_PUBLIC_BASE_URL", "https://media.fonetechedinburgh.co.uk")
        .strip()
        .rstrip("/")
    )

    missing_vars = [
        name
        for name, val in [
            ("R2_ENDPOINT_URL", endpoint_url),
            ("R2_ACCESS_KEY_ID", access_key),
            ("R2_SECRET_ACCESS_KEY", secret_key),
            ("R2_BUCKET_NAME", bucket_name),
            ("R2_PUBLIC_BASE_URL", os.environ.get("R2_PUBLIC_BASE_URL", "").strip()),
        ]
        if not val
    ]

    if not args.dry_run and missing_vars:
        print(
            f"ERROR: Missing required R2 configuration in .env: {', '.join(missing_vars)}\n"
            f"(Tip: pass --dry-run to preview R2 uploads before configuring credentials.)",
            file=sys.stderr,
        )
        return 1

    s3_client = None
    if not args.dry_run:
        s3_client = build_r2_client(endpoint_url, access_key, secret_key)

    prefix = args.prefix.strip().strip("/")

    candidates: list[dict[str, Any]] = []
    for entry in queue:
        if args.reel_id and entry["id"] != args.reel_id:
            continue
        if not args.force and entry.get("publicUrl"):
            continue
        candidates.append(entry)

    if args.limit is not None:
        candidates = candidates[: args.limit]

    if not candidates:
        print("All selected Reels already have publicUrl populated (use --force to re-upload).")
        return 0

    mode_str = "DRY RUN" if args.dry_run else f"LIVE UPLOAD -> s3://{bucket_name}"
    print("============================================================")
    print(f"Fone Tech Edinburgh — Cloudflare R2 Uploader [{mode_str}]")
    print(f"Uploading: {len(candidates)} / {len(queue)} MP4(s)")
    print("============================================================")

    if args.dry_run:
        for idx, entry in enumerate(candidates, start=1):
            file_name = entry.get("fileName") or f"{entry['id']}.mp4"
            local_mp4 = args.output_dir / file_name
            object_key = f"{prefix}/{local_mp4.name}" if prefix else local_mp4.name
            public_url = f"{public_base_url}/{object_key}"
            size_mb = local_mp4.stat().st_size / (1024 * 1024) if local_mp4.exists() else 0.0
            print(
                f"  [{idx}/{len(candidates)}] [DRY-RUN] {local_mp4.name} ({size_mb:.2f} MB) -> {public_url}"
            )
        return 0

    assert s3_client is not None
    write_lock = threading.Lock()
    uploaded_count = 0

    def upload_one(idx: int, entry: dict[str, Any]) -> str:
        nonlocal uploaded_count
        file_name = entry.get("fileName") or f"{entry['id']}.mp4"
        local_mp4 = args.output_dir / file_name
        if not local_mp4.exists():
            alt_path = ROOT_DIR / entry.get("filePath", "")
            local_mp4 = alt_path if alt_path.exists() else local_mp4
        if not local_mp4.exists():
            return f"  [WARN] Skipping {entry['id']}: local MP4 not found at {local_mp4}"

        object_key = f"{prefix}/{local_mp4.name}" if prefix else local_mp4.name
        public_url = f"{public_base_url}/{object_key}"
        size_mb = local_mp4.stat().st_size / (1024 * 1024)

        s3_client.upload_file(
            str(local_mp4),
            bucket_name,
            object_key,
            ExtraArgs={
                "ContentType": "video/mp4",
                "CacheControl": "public, max-age=31536000",
            },
        )
        with write_lock:
            entry["publicUrl"] = public_url
            uploaded_count += 1
            args.queue.write_text(
                json.dumps(queue, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        return f"  [{idx}/{len(candidates)}] Uploaded {local_mp4.name} ({size_mb:.2f} MB) -> {public_url}"

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [
            pool.submit(upload_one, idx, entry)
            for idx, entry in enumerate(candidates, start=1)
        ]
        for fut in as_completed(futures):
            print(fut.result(), flush=True)

    print(f"\nUploaded {uploaded_count} MP4(s) to R2 and updated {args.queue}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

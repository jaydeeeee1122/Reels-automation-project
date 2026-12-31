#!/usr/bin/env python3
"""
Fone Tech Edinburgh — 3-Mode Audio & Voiceover Generator

Manages the 3 audio/visual formats across `data/reels_batch_1.json`:
  - `male_vo`    (17 Reels): Warm male voiceover + low background music (0.12)
  - `female_vo`  (17 Reels): Warm female voiceover + low background music (0.12)
  - `music_only` (16 Reels): No voiceover — louder upbeat music (0.55) + SFX + 10s (300f)

Voice Synthesis Engine:
  1. Primary: ElevenLabs API (`ELEVENLABS_API_KEY` from `.env`) with expressive settings:
       stability=0.42, similarity_boost=0.78, style=0.35, use_speaker_boost=True
  2. Fallback: Free Microsoft Edge Neural TTS (`edge-tts`) using `en-GB-RyanNeural`
     and `en-GB-SoniaNeural` at calm `rate="-12%"` with natural `...` pauses.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import random
import subprocess
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

import edge_tts

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_BATCH = ROOT_DIR / "data" / "reels_batch_1.json"
VOICEOVER_DIR = ROOT_DIR / "public" / "audio" / "voiceovers"

FPS = 30
MUSIC_ONLY_FRAMES = 300  # Tight, punchy 10.0s clip for double-watch retention
END_BUFFER_SEC = 0.5

EDGE_MALE_VOICES = ["en-GB-RyanNeural", "en-GB-ThomasNeural"]
EDGE_FEMALE_VOICES = ["en-GB-SoniaNeural", "en-GB-LibbyNeural"]

DEFAULT_ELEVENLABS_MALE_ID = "JBFqnCBsd6RMkjVDRZzb"    # George (Warm British Male)
DEFAULT_ELEVENLABS_FEMALE_ID = "Xb7hH8MSUJpSbSDYk0k2"  # Alice (Warm British Female)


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


def is_valid_mode_sequence(modes: list[str], max_run: int = 2) -> bool:
    """Verify <= max_run identical audioModes in a row, organic non-cyclic feel,
    and all 3 distinct modes represented in the first 3 Reels for instant testing."""
    if len(set(modes[:3])) != 3:
        return False
    run = 1
    has_pair = False
    for i in range(1, len(modes)):
        if modes[i] == modes[i - 1]:
            run += 1
            has_pair = True
            if run > max_run:
                return False
        else:
            run = 1
    return has_pair


def build_audio_mode_schedule(total: int = 50, seed: int = 138) -> list[str]:
    """Build a randomized organic schedule of 17 male_vo, 17 female_vo, 16 music_only
    with never more than 2 of the same audioMode in a row."""
    if total == 50:
        target_counts = {"male_vo": 17, "female_vo": 17, "music_only": 16}
    else:
        base = total // 3
        rem = total - base * 3
        target_counts = {
            "male_vo": base + (1 if rem >= 1 else 0),
            "female_vo": base + (1 if rem >= 2 else 0),
            "music_only": base,
        }

    rng = random.Random(seed)
    for _ in range(500):
        rem_counts = dict(target_counts)
        modes: list[str] = []
        possible = True

        # Seed first 3 slots with a random permutation of the 3 distinct modes
        first_three = ["male_vo", "female_vo", "music_only"]
        rng.shuffle(first_three)
        for m in first_three[: min(3, total)]:
            if rem_counts[m] > 0:
                modes.append(m)
                rem_counts[m] -= 1

        for _step in range(len(modes), total):
            total_left = sum(rem_counts.values())
            candidates: list[tuple[str, int]] = []
            for mode_name, cnt in rem_counts.items():
                if cnt <= 0:
                    continue
                if len(modes) >= 2 and modes[-1] == mode_name and modes[-2] == mode_name:
                    continue
                # Feasibility check: ensure no other single mode exceeds 2 * (others + 1)
                others_if_picked = total_left - 1
                feasible = True
                for other_mode, other_cnt in rem_counts.items():
                    c_after = cnt - 1 if other_mode == mode_name else other_cnt
                    rest_after = others_if_picked - c_after
                    if c_after > 2 * (rest_after + 1):
                        feasible = False
                        break
                if feasible:
                    candidates.append((mode_name, cnt))

            if not candidates:
                possible = False
                break

            weight_sum = sum(w for _, w in candidates)
            pick_val = rng.uniform(0, weight_sum)
            acc = 0.0
            chosen = candidates[-1][0]
            for m_name, w in candidates:
                acc += w
                if pick_val <= acc:
                    chosen = m_name
                    break

            modes.append(chosen)
            rem_counts[chosen] -= 1

        if possible and (total < 6 or is_valid_mode_sequence(modes, max_run=2)):
            return modes

    raise RuntimeError("Failed to construct valid audioMode schedule")


def assign_modes_and_voices(
    batch: list[dict[str, Any]], seed: int = 138, use_elevenlabs: bool = False
) -> None:
    modes = build_audio_mode_schedule(total=len(batch), seed=seed)
    rng = random.Random(seed + 7)

    el_male_id = os.environ.get("ELEVENLABS_MALE_VOICE_ID", "").strip() or DEFAULT_ELEVENLABS_MALE_ID
    el_female_id = os.environ.get("ELEVENLABS_FEMALE_VOICE_ID", "").strip() or DEFAULT_ELEVENLABS_FEMALE_ID

    male_idx = 0
    female_idx = 0
    edge_males = [EDGE_MALE_VOICES[i % 2] for i in range(sum(1 for m in modes if m == "male_vo"))]
    edge_females = [EDGE_FEMALE_VOICES[i % 2] for i in range(sum(1 for m in modes if m == "female_vo"))]
    # Keep en-GB-RyanNeural & en-GB-SoniaNeural first so initial test Reels feature them directly
    if edge_males:
        rem_m = edge_males[1:]
        rng.shuffle(rem_m)
        edge_males = ["en-GB-RyanNeural", *rem_m]
    if edge_females:
        rem_f = edge_females[1:]
        rng.shuffle(rem_f)
        edge_females = ["en-GB-SoniaNeural", *rem_f]

    for item, mode in zip(batch, modes):
        item["audioMode"] = mode
        if mode == "male_vo":
            item["voiceGender"] = "male"
            item["voice"] = el_male_id if use_elevenlabs else edge_males[male_idx]
            male_idx += 1
        elif mode == "female_vo":
            item["voiceGender"] = "female"
            item["voice"] = el_female_id if use_elevenlabs else edge_females[female_idx]
            female_idx += 1
        else:
            item["voiceGender"] = None
            item["voice"] = None
            item["voiceoverFile"] = None
            item["voiceoverDurationSec"] = None
            item["durationInFrames"] = MUSIC_ONLY_FRAMES


def format_clause_for_pause(text: str) -> str:
    clean = text.strip()
    if not clean:
        return ""
    if clean.endswith("..."):
        return clean
    if clean[-1] == ".":
        return clean[:-1] + "..."
    if clean[-1] in "!?":
        return clean + " ..."
    return clean + "..."


def build_spoken_cta(cta_text: str) -> str:
    lower = cta_text.lower()
    if lower.startswith("save this"):
        return "Save this before your next drop... Find us at 138 Rose Street."
    if lower.startswith("share this"):
        return "Share this with a friend with a cracked screen."
    if lower.startswith("whatsapp us"):
        return "Message Fone Tech Edinburgh on WhatsApp for a quick quote."
    if lower.startswith("pop into"):
        return "Pop into Fone Tech Edinburgh at 138 Rose Street."
    return "Pop into Fone Tech Edinburgh at 138 Rose Street."


def build_narration_script(item: dict[str, Any]) -> str:
    segments = [
        format_clause_for_pause(item["hookText"]),
        *(format_clause_for_pause(bp) for bp in item["bodyPoints"]),
        build_spoken_cta(item.get("ctaText") or item.get("ctaHeadline", "")),
    ]
    return " ".join(segments)


DIRECT_FFPROBE = (
    ROOT_DIR
    / "node_modules"
    / "@remotion"
    / "compositor-win32-x64-msvc"
    / "ffprobe.exe"
)


def probe_duration_sec(mp3_path: Path) -> float | None:
    try:
        cmd = (
            [str(DIRECT_FFPROBE)]
            if DIRECT_FFPROBE.exists()
            else ["npx.cmd" if sys.platform == "win32" else "npx", "remotion", "ffprobe"]
        )
        proc = subprocess.run(
            [
                *cmd,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(mp3_path),
            ],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return round(float(proc.stdout.strip()), 2)
    except Exception:
        pass
    return None


def synthesize_elevenlabs(
    script: str, out_path: Path, voice_id: str, api_key: str
) -> float | None:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128"
    payload = {
        "text": script,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {
            "stability": 0.42,
            "similarity_boost": 0.78,
            "style": 0.35,
            "use_speaker_boost": True,
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            out_path.write_bytes(resp.read())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"ElevenLabs API HTTP {exc.code}: {body}") from exc
    return probe_duration_sec(out_path)


async def synthesize_edge_tts(
    script: str, out_path: Path, voice: str, rate: str
) -> float | None:
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            comm = edge_tts.Communicate(text=script, voice=voice, rate=rate)
            await comm.save(str(out_path))
            return probe_duration_sec(out_path)
        except Exception as exc:
            last_err = exc
            if attempt < 2:
                await asyncio.sleep(1.0 * (attempt + 1))
    assert last_err is not None
    raise last_err


async def run_batch(args: argparse.Namespace) -> int:
    load_dotenv_file(ROOT_DIR / ".env")

    if not args.batch.exists():
        print(f"ERROR: Batch file not found: {args.batch}", file=sys.stderr)
        return 1

    batch: list[dict[str, Any]] = json.loads(args.batch.read_text(encoding="utf-8"))
    VOICEOVER_DIR.mkdir(parents=True, exist_ok=True)

    elevenlabs_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    use_elevenlabs = bool(elevenlabs_key) and not args.force_edge_tts

    needs_assignment = (
        args.reassign_modes
        or not all(item.get("audioMode") in {"male_vo", "female_vo", "music_only"} for item in batch)
        or Counter(item.get("audioMode") for item in batch)
        != Counter({"male_vo": 17, "female_vo": 17, "music_only": 16})
    )
    if needs_assignment:
        assign_modes_and_voices(batch, seed=args.seed, use_elevenlabs=use_elevenlabs)

    # Remove any stale voiceover MP3s for entries assigned to `music_only`
    for item in batch:
        if item.get("audioMode") == "music_only":
            stale_mp3 = VOICEOVER_DIR / f"{item['id']}.mp3"
            if stale_mp3.exists():
                stale_mp3.unlink()

    mode_counts = Counter(item["audioMode"] for item in batch)

    print("============================================================")
    print("Fone Tech Edinburgh — 3-Mode Audio & Voiceover Pipeline")
    print(f"50-Reel Audio Mix : {dict(mode_counts)}")
    if use_elevenlabs:
        print(
            "TTS Engine        : ElevenLabs Expressive "
            "(stability=0.42, similarity_boost=0.78, style=0.35, speaker_boost=True)"
        )
    else:
        print(
            f"NOTE: ELEVENLABS_API_KEY not set in .env -> falling back to free edge-tts "
            f"(en-GB-RyanNeural / en-GB-SoniaNeural at rate='{args.rate}')."
        )
    print("============================================================")

    targets = batch
    if args.reel_id:
        targets = [x for x in batch if x["id"] == args.reel_id]
        if not targets:
            print(f"ERROR: Reel id '{args.reel_id}' not found.", file=sys.stderr)
            return 1
    elif args.limit is not None:
        targets = batch[: args.limit]

    sem = asyncio.Semaphore(4)

    async def process_one(idx: int, item: dict[str, Any]) -> None:
        rid = item["id"]
        mode = item["audioMode"]

        if mode == "music_only":
            item["voice"] = None
            item["voiceGender"] = None
            item["voiceoverFile"] = None
            item["voiceoverDurationSec"] = None
            item["durationInFrames"] = MUSIC_ONLY_FRAMES
            print(
                f"[{idx}/{len(targets)}] {rid} | audioMode=music_only -> "
                f"skipped TTS (voiceoverFile=null, {MUSIC_ONLY_FRAMES} frames / 10.0s)"
            )
            return

        out_mp3 = VOICEOVER_DIR / f"{rid}.mp3"
        if not args.force and out_mp3.exists() and out_mp3.stat().st_size > 0:
            dur = probe_duration_sec(out_mp3)
            if dur is not None and dur > 1.0:
                frames = math.ceil((dur + END_BUFFER_SEC) * FPS)
                print(
                    f"[{idx}/{len(targets)}] {rid} | audioMode={mode} -> "
                    f"cached {out_mp3.name} ({dur:.2f}s -> {frames} frames)"
                )
                return

        script = build_narration_script(item)
        async with sem:
            if use_elevenlabs:
                el_voice_id = (
                    os.environ.get("ELEVENLABS_MALE_VOICE_ID", "").strip()
                    or DEFAULT_ELEVENLABS_MALE_ID
                    if mode == "male_vo"
                    else os.environ.get("ELEVENLABS_FEMALE_VOICE_ID", "").strip()
                    or DEFAULT_ELEVENLABS_FEMALE_ID
                )
                item["voice"] = el_voice_id
                dur = await asyncio.to_thread(
                    synthesize_elevenlabs,
                    script,
                    out_mp3,
                    el_voice_id,
                    elevenlabs_key,
                )
                engine_label = f"ElevenLabs ({el_voice_id})"
            else:
                fallback_voice = (
                    item.get("voice")
                    if str(item.get("voice", "")).startswith("en-GB-")
                    else (
                        "en-GB-RyanNeural"
                        if mode == "male_vo"
                        else "en-GB-SoniaNeural"
                    )
                )
                item["voice"] = fallback_voice
                dur = await synthesize_edge_tts(
                    script, out_mp3, voice=fallback_voice, rate=args.rate
                )
                engine_label = f"edge-tts ({fallback_voice})"

            size_kb = out_mp3.stat().st_size / 1024.0
            frames = math.ceil((dur + END_BUFFER_SEC) * FPS) if dur is not None else 450
            print(
                f"[{idx}/{len(targets)}] {rid} | {mode} | {engine_label} -> "
                f"{out_mp3.name} ({dur:.2f}s -> {frames}f, {size_kb:.1f} KB)"
                if dur is not None
                else f"[{idx}/{len(targets)}] {rid} | {mode} -> {out_mp3.name} ({size_kb:.1f} KB)"
            )

    await asyncio.gather(*(process_one(idx, item) for idx, item in enumerate(targets, start=1)))

    # Sync `voiceoverFile`, `voiceoverDurationSec`, and `durationInFrames` across all 50 items
    active_vo = 0
    for item in batch:
        if item["audioMode"] == "music_only":
            item["voice"] = None
            item["voiceGender"] = None
            item["voiceoverFile"] = None
            item["voiceoverDurationSec"] = None
            item["durationInFrames"] = MUSIC_ONLY_FRAMES
            continue

        candidate = VOICEOVER_DIR / f"{item['id']}.mp3"
        if candidate.exists() and candidate.stat().st_size > 0:
            dur = probe_duration_sec(candidate)
            item["voiceoverFile"] = f"audio/voiceovers/{item['id']}.mp3"
            item["voiceoverDurationSec"] = dur
            item["durationInFrames"] = (
                math.ceil((dur + END_BUFFER_SEC) * FPS) if dur is not None else 450
            )
            active_vo += 1
        else:
            item["voiceoverFile"] = None
            item["voiceoverDurationSec"] = None
            item["durationInFrames"] = 450

    args.batch.write_text(
        json.dumps(batch, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        f"\nUpdated {args.batch} ({active_vo}/34 VO entries generated; 16 music_only entries set to 300 frames / 10.0s)."
    )
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Assign 3 audioModes and generate ElevenLabs / edge-tts voiceovers"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process the first N Reels in the batch (e.g. --limit=3)",
    )
    parser.add_argument(
        "--id",
        dest="reel_id",
        default=None,
        help="Process a single Reel ID (e.g. --id reel_01)",
    )
    parser.add_argument(
        "--rate",
        default="-12%",
        help="Fallback edge-tts speech rate (default: -12%%)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=138,
        help="Random seed for balanced 17/17/16 audioMode schedule (default: 138)",
    )
    parser.add_argument(
        "--reassign-modes",
        action="store_true",
        help="Force reshuffling the 17/17/16 audioMode assignment across all 50 Reels",
    )
    parser.add_argument(
        "--force-edge-tts",
        action="store_true",
        help="Use edge-tts even if ELEVENLABS_API_KEY is configured",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-synthesize MP3s even if already cached in public/audio/voiceovers/",
    )
    parser.add_argument(
        "--batch",
        type=Path,
        default=DEFAULT_BATCH,
        help="Path to reels_batch_1.json",
    )
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_batch(parse_args())))

"""Generate every missing VO line with the Google Gemini TTS REST API.

One request per line, one distinct prebuilt voice per speaker group, so the
cast sounds like different actors. Unary requests return a complete WAV
(24 kHz mono, 16-bit PCM); it is written to ``assets/voice/<Speaker>/VO_xxx.wav``
and, when ffmpeg is available, an Ogg Vorbis twin as well. The game's
``audio.voice`` scanner picks either extension up by ID.

Setup: a Google AI Studio API key, passed as --api-key, GEMINI_API_KEY,
GOOGLE_API_KEY, or in a gitignored ``.gemini_api_key`` at the repo root.

Usage:
    python tools/vo_generate_google.py --dry-run
    python tools/vo_generate_google.py --limit 2          # smoke-test the API
    python tools/vo_generate_google.py                    # all missing lines
    python tools/vo_generate_google.py --retry-failed
"""
import argparse
import base64
import concurrent.futures
import json
import os
import random
import re
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
SRC = ROOT / "src"
VOICE_DIR = ROOT / "assets" / "voice"
PROGRESS = ROOT / "build" / "vo_generate_progress.json"
API_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
DEFAULT_MODEL = "gemini-3.8-flash-tts"
KEY_FILE = ROOT / ".gemini_api_key"

for _p in (str(SRC), str(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from audio import voice  # noqa: E402
from audio.voice_manifest import VOICE_LINES  # noqa: E402
from vo_batch import GROUP_SPECS, SPEAKER_TO_GROUP  # noqa: E402

# Each group gets its own prebuilt Gemini voice (30 available). Names and the
# short delivery direction are data, not code - change them here to recast.
VOICE_BY_GROUP = {
    "00_NARRATOR": ("Charon", "measured, low, documentary narration"),
    "01_RETARDOVICI": ("Orus", "cold, polished, quiet authority"),
    "02_UCILEV": ("Iapetus", "flat, clinical, unhurried"),
    "03_MARU": ("Algenib", "weathered, raspy, urgent under fire"),
    "04_VASILE": ("Gacrux", "weary senior officer, controlled authority"),
    "05_BIRIBEL": ("Alnilam", "terse, stoic, low and clipped"),
    "06_BODI": ("Schedar", "grounded rural farmer, dry deadpan"),
    "07_ALEX": ("Puck", "young, energetic, slightly nervous"),
    "08_VOLKOV": ("Zubenelgenubi", "sharp, wry, quietly resigned"),
    "09_ANCHOR": ("Rasalgethi", "crisp, rehearsed broadcast cadence"),
    "10_PA_SYSTEM": ("Erinome", "clipped, official, unemotional"),
    "11_GUARD_COMMS": ("Fenrir", "terse tactical shouts under stress"),
    "12_ANDREI_M": ("Autonoe", "flustered, territorial, high-strung"),
    "13_HUNGRY_KID": ("Leda", "quiet, exhausted, grateful child"),
    "14_OLD_WOMAN": ("Sulafat", "frail, earnest, hushed warning"),
    "15_DETAINED_MAN": ("Enceladus", "breathless, pleading civilian"),
    "16_SOLDIERS_A": ("Algieba", "gruff, cautious checkpoint soldier"),
    "17_SOLDIERS_B": ("Achird", "young enlisted guard, matter-of-fact"),
    "18_BALACEANU": ("Kore", "furious authoritarian official"),
    "19_GABI": ("Sadaltager", "calm squadmate doing reconnaissance"),
    "20_DARIUS": ("Zephyr", "tense squadmate, bright radio report"),
    "21_SEBY": ("Laomedeia", "alert young squadmate, excited"),
}
# Labels not present in vo_batch.SPEAKER_TO_GROUP.
EXTRA_SPEAKERS = {"ENEMY": "16_SOLDIERS_A"}


def group_for(speaker):
    return SPEAKER_TO_GROUP.get((speaker or "").upper()) or EXTRA_SPEAKERS.get((speaker or "").upper())


def tts_text(text):
    """Verbatim transcript plus pause/vocal tags; speech style lives in metadata."""
    t = (text or "").replace("\r", " ").replace("\n", " <short pause> ")
    t = re.sub(r"\s*/\s*", " <short pause> ", t)
    t = t.replace("\u2026", "...")
    t = re.sub(r"\s+", " ", t).strip()
    if t.lower().startswith("cough..."):
        t = "<cough> " + t[len("cough..."):].lstrip()
    return t


def resolve_key(cli_key):
    key = (cli_key or os.environ.get("GEMINI_API_KEY")
           or os.environ.get("GOOGLE_API_KEY") or "")
    if not key and KEY_FILE.is_file():
        key = KEY_FILE.read_text(encoding="utf-8").strip()
    return key.strip()


def load_progress():
    try:
        return json.loads(PROGRESS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"generated": [], "failed": {}}


def save_progress(progress):
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(PROGRESS.parent), suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(progress, fh, indent=1, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, PROGRESS)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def extract_audio(payload):
    """Base64 WAV from an Interactions response (or an old generateContent one)."""
    blocks = []
    if isinstance(payload.get("output_audio"), dict):
        blocks.append(payload["output_audio"])
    for step in payload.get("steps") or []:
        for item in step.get("content") or []:
            if item.get("type") == "audio" or item.get("inline_data"):
                blocks.append(item)
    for cand in payload.get("candidates") or []:
        for part in (cand.get("content") or {}).get("parts") or []:
            inline = part.get("inline_data")
            if inline:
                blocks.append({"data": inline.get("data"),
                               "mime_type": inline.get("mime_type")})
    for block in blocks:
        data = block.get("data") or (block.get("inline_data") or {}).get("data")
        if not data:
            continue
        raw = base64.b64decode(data)
        if raw[:4] == b"RIFF" and raw[8:12] == b"WAVE":
            return raw
        raise RuntimeError(f"unexpected audio format: {raw[:16]!r}")
    raise RuntimeError("no audio in response: " + json.dumps(payload)[:400])


def request_tts(session, key, model, text, style, voice_name, attempts=5):
    body = {
        "model": model,
        "input": [{"type": "user_input", "content": [{
            "type": "text", "text": text,
            "annotations": [{"type": "speech_metadata", "style": style}],
        }]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice_name}]},
    }
    rng = random.Random(0)  # retry jitter only; never touches the game RNG
    for attempt in range(1, attempts + 1):
        try:
            resp = session.post(API_URL, headers={"x-goog-api-key": key,
                                                  "Content-Type": "application/json"},
                                json=body, timeout=120)
        except requests.RequestException as exc:
            err = f"network: {exc}"
        else:
            if resp.status_code == 200:
                return extract_audio(resp.json())
            err = f"HTTP {resp.status_code}: {resp.text[:300]}"
            if resp.status_code in (400, 401, 402, 403, 404, 422):
                break  # configuration/model/key/credits problem: retrying will not help
            retry_after = resp.headers.get("Retry-After")
            if retry_after:
                time.sleep(min(30.0, float(retry_after)))
                continue
        if attempt == attempts:
            break
        time.sleep(min(20.0, (2.0 ** attempt) + rng.random()))
    raise RuntimeError(err)


def encode_ogg(wav_path, ogg_path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    import subprocess
    result = subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-i", str(wav_path),
         "-c:a", "libvorbis", "-q:a", "4", str(ogg_path)],
        capture_output=True, text=True)
    if result.returncode or not ogg_path.is_file() or ogg_path.stat().st_size == 0:
        if ogg_path.exists():
            ogg_path.unlink()
        return False
    return True


def generate_one(job, key, model, session):
    vo_id, speaker, text, group = job
    voice_name, style = VOICE_BY_GROUP[group]
    raw = request_tts(session, key, model, tts_text(text), style, voice_name)
    if len(raw) < 44:
        raise RuntimeError(f"tiny WAV ({len(raw)} bytes)")
    folder = GROUP_SPECS[group][0]
    out_dir = VOICE_DIR / folder
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = out_dir / f"{vo_id}.wav"
    fd, tmp = tempfile.mkstemp(dir=str(out_dir), suffix=".wav")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        os.replace(tmp, wav_path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    encode_ogg(wav_path, out_dir / f"{vo_id}.ogg")
    return vo_id


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--api-key", help="Gemini API key (else env or .gemini_api_key)")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, help="only the first N missing lines")
    ap.add_argument("--only-group", help="e.g. 03_MARU")
    ap.add_argument("--retry-failed", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    progress = load_progress()
    jobs = []
    for vo_id, speaker, text in VOICE_LINES:
        if voice.has_file(vo_id) or vo_id in progress["generated"]:
            continue
        if not args.retry_failed and vo_id in progress["failed"]:
            continue
        group = group_for(speaker)
        if not group:
            print(f"[vo-google] WARNING: no group for speaker {speaker!r} ({vo_id})")
            continue
        if args.only_group and group != args.only_group:
            continue
        jobs.append((vo_id, speaker, text, group))
    if args.limit:
        jobs = jobs[:args.limit]

    by_group = {}
    for vo_id, _sp, _tx, group in jobs:
        by_group[group] = by_group.get(group, 0) + 1
    print(f"[vo-google] {len(jobs)} line(s) to generate across "
          f"{len(by_group)} voice actor(s):")
    for group, n in sorted(by_group.items()):
        print(f"  {n:3}  {group:18} {VOICE_BY_GROUP[group][0]}")
    if args.dry_run:
        for job in jobs[:5]:
            print(f"  sample {job[0]} [{job[3]}]: {tts_text(job[2])[:90]}")
        return

    key = resolve_key(args.api_key)
    if not key:
        sys.exit("[vo-google] no API key: set GEMINI_API_KEY or use --api-key")
    session = requests.Session()

    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(generate_one, job, key, args.model, session): job
                   for job in jobs}
        for future in concurrent.futures.as_completed(futures):
            vo_id = futures[future][0]
            try:
                got = future.result()
            except Exception as exc:
                progress["failed"][vo_id] = str(exc)[:500]
                print(f"[vo-google] FAIL {vo_id}: {str(exc)[:200]}", flush=True)
            else:
                progress["generated"].append(got)
                progress["failed"].pop(got, None)
                done += 1
                print(f"[vo-google] OK   {got} ({done}/{len(jobs)})", flush=True)
            save_progress(progress)

    print(f"[vo-google] generated {done}/{len(jobs)}, "
          f"{len(progress['failed'])} failed; "
          f"run `python tools/vo_batch.py sync-manifest` to update the manifest.")
    if progress["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

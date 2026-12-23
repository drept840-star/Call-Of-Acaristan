"""Split a generated multi-line WAV into named VO takes using local Whisper STT.

Silence detection alone is ambiguous when a TTS line has internal pauses:
`vo_batch.py split` found 17 islands for 8 Retardovici lines. This tool
transcribes the WAV with faster-whisper (word timestamps), assigns words to
the expected lines, trims any words the model added after a line, and cuts the
audio at the spoken word boundaries instead of at silence guesses.

Usage:
    python tools/vo_split_whisper.py "assets/voice/Retardovici/Generated Audio ...wav" \
        --batch 01_RETARDOVICI
    python tools/vo_split_whisper.py <wav> --batch 01_RETARDOVICI --install
"""
import argparse
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
SRC = ROOT / "src"
for _p in (str(SRC), str(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import vo_batch as VB  # noqa: E402
from audio import voice  # noqa: E402


def words_of(text):
    return re.findall(r"[a-z0-9']+", (text or "").lower())


def line_words(word_list, start, end, tol=0.35):
    return [w for w in word_list if start - tol <= w[0] <= end + tol]


def trim_extra(spoken_tokens, expected_tokens, spoken_words):
    """Drop trailing words the model improvised after finishing the line."""
    if not spoken_tokens or not expected_tokens:
        return spoken_words
    if len(spoken_tokens) <= len(expected_tokens):
        return spoken_words          # never cut a real word on a fuzzy match
    sm = difflib.SequenceMatcher(None, expected_tokens, spoken_tokens, autojunk=False)
    last = max((j + n - 1 for _i, j, n in sm.get_matching_blocks() if n), default=-1)
    # Only trim when the line's expected tail was actually heard near the end;
    # otherwise a misrecognised final word would be cut along with the extra.
    if last < len(expected_tokens) - 3 or last >= len(spoken_tokens) - 1:
        return spoken_words
    pos, idx = 0, None
    for wi, word in enumerate(spoken_words):
        pos += len(words_of(word[2]))
        if pos > last:
            idx = wi
            break
    return spoken_words[:idx + 1] if idx is not None else spoken_words


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("wav")
    group_or_batch = ap.add_mutually_exclusive_group(required=True)
    group_or_batch.add_argument("--batch", help="batch id in build/vo_scripts4/batches.json")
    group_or_batch.add_argument("--group", help="speaker group id, e.g. 01_RETARDOVICI")
    ap.add_argument("--meta", default=str(ROOT / "build" / "vo_scripts4" / "batches.json"))
    ap.add_argument("--model", default="tiny.en")
    ap.add_argument("--install", action="store_true", help="write takes (default: dry run)")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    from faster_whisper import WhisperModel

    wav = Path(args.wav)
    if not wav.is_file():
        sys.exit(f"WAV not found: {wav}")
    if args.group:
        from audio.voice_manifest import VOICE_LINES
        folder = VB._folder_and_style(args.group)[0]
        lines = [{
            "vo_id": vo, "speaker": sp, "text": tx,
            "tts_text": VB._clean_for_tts(tx), "units": voice._speech_units(tx),
        } for vo, sp, tx in VOICE_LINES if VB._group_for(vo, sp) == args.group]
        batch = {"batch_id": args.group, "folder": folder, "lines": lines}
    else:
        meta_path = Path(args.meta)
        if not meta_path.is_file():
            sys.exit(f"batches.json not found: {meta_path} (run tools/vo_scripts4.py)")
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        batch = next((b for b in data.get("batches", []) if b["batch_id"] == args.batch), None)
        if batch is None:
            sys.exit(f"unknown batch {args.batch!r}")
        lines = batch["lines"]
    n = len(lines)

    samples, sr = VB._load_audio_mono(wav)
    total_s = len(samples) / float(sr)
    env, dt = VB._rms_envelope(samples, sr, hop_s=0.01)
    islands = VB._find_islands(env, dt, merge_gap_s=0.5)
    if len(islands) < n:
        sys.exit(f"only {len(islands)} speech islands for {n} lines")
    # Island -> line assignment gives a rough first pass; word timestamps refine it.
    rough = VB._partition_islands_dp(islands, [lm["units"] for lm in lines])

    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(str(wav), beam_size=5,
                                       word_timestamps=True, vad_filter=False)
    words = []
    for seg in segments:
        for w in seg.words or []:
            words.append((float(w.start), float(w.end), w.word))
    if not words:
        sys.exit("Whisper found no words in the WAV")

    cuts, ratios = [], []
    for i, (lm, span) in enumerate(zip(lines, rough)):
        a, b = span
        chosen = line_words(words, a, b)
        if not chosen:
            sys.exit(f"no transcribed words for {lm['vo_id']} near {a:.2f}-{b:.2f}")
        spoken_tokens = words_of(" ".join(w[2] for w in chosen))
        chosen = trim_extra(spoken_tokens, words_of(lm["text"]), chosen)
        start = max(0.0, min(chosen[0][0] - 0.06, a + 0.10))
        end = min(total_s, max(chosen[-1][1] + 0.12, b - 0.10))
        if i:
            start = max(start, (cuts[i - 1][1] + chosen[0][0]) * 0.5 - 0.05)
        cuts.append((start, end))
        spoken = " ".join(w[2].strip() for w in chosen)
        ratio = difflib.SequenceMatcher(None, words_of(lm["text"]),
                                        words_of(spoken), autojunk=False).ratio()
        ratios.append(ratio)
        flag = "OK" if ratio >= 0.70 else "CHECK"
        print(f"[{flag}] {lm['vo_id']} {start:6.2f}-{end:6.2f} "
              f"({end-start:4.2f}s, match {ratio:4.2f})")
        print(f"       expected: {lm['tts_text']}")
        print(f"       heard   : {spoken}")

    if min(ratios) < 0.70:
        print("\nWARNING: at least one line has a low text match - spot-listen before shipping.")

    voice._scan_files()
    out_dir = VB._resolve_speaker_dir(batch["folder"])
    if not args.install:
        print("\nDRY RUN - pass --install to write the takes")
        return

    written = 0
    for i, (lm, (start, end)) in enumerate(zip(lines, cuts)):
        vo_id = lm["vo_id"]
        if not args.overwrite and voice.has_file(vo_id):
            print(f"[SKIP] {vo_id}: a take already exists (use --overwrite)")
            continue
        lo = 0.0 if i == 0 else (cuts[i - 1][1] + start) * 0.5
        hi = total_s if i == n - 1 else (end + cuts[i + 1][0]) * 0.5
        pcm = VB._process_clip(samples, sr, start, end, lo, hi)
        dst = VB._write_take(pcm, sr, out_dir, vo_id, fmt="auto")
        voice._files[vo_id] = str(dst)
        written += 1
        print(f"[WROTE] {vo_id} -> {dst}")
    print(f"\nInstalled {written} take(s) into {out_dir}")
    print("Next: python tools/vo_batch.py sync-manifest && python tools/build_radio_cache.py")


if __name__ == "__main__":
    main()

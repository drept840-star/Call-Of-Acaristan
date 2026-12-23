"""Build copy-paste VO scripts: grouped by speaker, four lines per batch.

Every line is followed by a literal ``<Pause>`` marker so a generated WAV has
clean silence islands between takes. Output goes to ``build/vo_scripts4/``:

    batches/<GROUP>_NN.txt   paste one file into AI Studio Speech generation
    speakers/<GROUP>.txt     whole speaker in one script (for a single big WAV)
    batches.json             consumed by ``vo_batch.py split --out build/vo_scripts4``
    TRANSCRIPT.txt           batch -> VO id -> exact text (for AI transcription)
    README.txt               paste / download / split instructions

Usage:
    python tools/vo_scripts4.py
    python tools/vo_scripts4.py --batch-size 4 --speaker MARU
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
SRC = ROOT / "src"
OUT = ROOT / "build" / "vo_scripts4"

for _p in (str(SRC), str(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import vo_batch as VB  # noqa: E402
from audio import voice  # noqa: E402

try:
    from vo_generate_google import VOICE_BY_GROUP
except ImportError:  # pragma: no cover - optional cross-reference
    VOICE_BY_GROUP = {}

PAUSE_RULE = (
    "Read ONLY the exact text in the TEXT block. Each line is one separate take. "
    "After every line there is a literal '<Pause>' marker: stop speaking completely "
    "and leave a full 2.5-second silent gap before the next line. Do not read the "
    "word 'Pause', do not number the lines, and add no commentary."
)

# Short base delivery per group, used when a line has no explicit override.
DIRECTION_BY_GROUP = {
    "01_RETARDOVICI": "Cold, measured authority, dry contempt; never shouts.",
    "02_UCILEV": "Flat, clinical, dead calm; no theatricality.",
    "03_MARU": "Raspy, grounded; urgent in combat, dry when quiet.",
    "04_VASILE": "Weary senior officer; controlled, guilt just under the surface.",
    "07_ALEX": "Young and eager; nervous energy, voice tightens under fire.",
    "08_VOLKOV": "Wry, tired fixer; quiet resignation in the final lines.",
    "10_PA_SYSTEM": "Flat official broadcast; clipped, unemotional.",
    "11_GUARD_COMMS": "Terse radio operator; clipped and stressed.",
    "13_HUNGRY_KID": "Small, exhausted, grateful; barely above a whisper.",
    "14_OLD_WOMAN": "Frail and hushed; earnest warning, very quiet.",
    "15_DETAINED_MAN": "Breathless, pleading; voice breaking with relief.",
    "16_SOLDIERS_A": "Gruff working-class soldier; low and cautious.",
    "17_SOLDIERS_B": "Young enlisted guard; matter-of-fact, slightly tense.",
    "18_BALACEANU": "Furious authoritarian; yelling into a live microphone.",
    "19_GABI": "Calm squadmate; quiet tactical reconnaissance.",
    "20_DARIUS": "Tense squadmate; static-fried radio report.",
    "21_SEBY": "Alert young spotter; excitement rising into fear.",
}
# Hand-picked beats where the generic direction would be wrong.
LINE_DIRECTION = {
    "VO_007": "Panic turning to fury; the second 'CUT THE FEED' is a shouted bark.",
    "VO_014": "Slow, deliberate threat; each clause lands like a scheduled execution.",
    "VO_037": "Quiet, almost to himself; a man hoping he is not too late.",
    "VO_040": "Alarm rising; the second 'Biribel' cracks with fear.",
    "VO_043": "Sharp warning shout, cut short by the rifle crack.",
    "VO_065": "Low urgent command, clipped to fit the radio channel.",
    "VO_093": "Full-throated urgency; shouting over gunfire.",
    "VO_110": "Cut off mid-word; sudden fear, no completion.",
    "VO_112": "Raw scream, no restraint.",
    "VO_115": "Desperate, breathless, straining to keep hold.",
    "VO_116": "Radio distress call, clipped and formal, then cut off.",
    "VO_119": "Countdown cadence; fast, precise, no hesitation.",
    "VO_150": "Dry, flat resignation; nothing left to sell.",
    "VO_154": "Quiet apology, almost embarrassed.",
    "VO_183": "Cold, final; engine idling behind the words.",
    "VO_223": "Flat, decided; grief held down under the plain statement.",
    "VO_227": "Pinned and panicking; shouting for help.",
    "VO_255": "Quiet disbelief; a man who already knows the answer.",
    "VO_295": "Sudden bark; fear for the other person, not himself.",
    "VO_312": "Reading the evidence aloud; realization dawns mid-sentence.",
    "VO_318": "Defensive, tired justification; not quite an apology.",
    "VO_370": "Cold and final; no anger left, just a verdict.",
    "VO_375": "Shock turning to horror as the barn goes up.",
    "VO_377": "Panicked, urgent; calling out a casualty.",
    "VO_380": "Weak, starving, timid; a cough at the start.",
    "VO_384": "Hushed, urgent whisper; the numbers are the whole point.",
    "VO_386": "Quiet, steady; the line lands as a settled fact.",
    "VO_399": "Dry, unimpressed; a long wait is over.",
    "VO_402": "Careful, almost curious; he is testing the answer.",
    "VO_415": "Distraught, rushed; apology stacking on apology.",
    "VO_425": "Indignant, high-strung panic.",
    "VO_434": "Sharp warning, shouted over rotor noise.",
    "VO_438": "Pain held down; insisting he is fine.",
    "VO_440": "Cut off mid-word as the aircraft goes down.",
    "VO_444": "Weak, bleeding, matter-of-fact about the leg.",
    "VO_446": "Quiet, firm; a promise, not a threat.",
    "VO_448": "Cold contempt; he enjoys the explanation.",
    "VO_450": "Soft, poisonous instruction.",
    "VO_478": "Calm, almost polite; he has already written the country off.",
    "VO_481": "Colonel's command; flat, absolute, no emotion.",
}


def direction_for(lm):
    vo_id = lm["vo_id"]
    if vo_id in LINE_DIRECTION:
        return LINE_DIRECTION[vo_id]
    text = lm["tts_text"]
    base = DIRECTION_BY_GROUP.get(lm.get("group_id", ""), "")
    upper = text.upper()
    if "MAYDAY" in upper or "?" in text and text.endswith("!"):
        return "Distress-call cadence; urgent, clipped, formal."
    if "!" in text and any(w in upper for w in ("MOVE", "GO", "DOWN", "NOW", "FIRE", "SNIPER")):
        return "Shouted tactical command; hard, urgent, no wasted breath."
    if text.endswith("..."):
        return "Trailing off; quiet, uncertain, leave air at the end."
    if "?" in text:
        return "Questioning, searching; let the doubt sit on the last word."
    if base:
        return base
    return "Natural restrained delivery; no theatrical emphasis."


def chunks(items, size):
    return [items[i:i + size] for i in range(0, len(items), size)]


def text_lines(lines_meta, size):
    out = []
    for i, lm in enumerate(lines_meta, 1):
        out.append(lm["tts_text"])
        out.append("<Pause>")
        if size and i % size == 0 and i < len(lines_meta):
            out.append("")
    return out


def batch_script(batch, size):
    folder = batch["folder"]
    voice_name = VOICE_BY_GROUP.get(batch["group_id"], ("", ""))[0]
    lines = [
        f"BATCH: {batch['batch_id']}   ({len(batch['lines'])} takes -> assets/voice/{folder}/)",
        f"SAVE DOWNLOADED WAV AS: {(OUT / 'audio' / (batch['batch_id'] + '.wav')).as_posix()}",
        f"SUGGESTED VOICE (AI Studio): {voice_name}" if voice_name else "",
        "",
        "=== 1. STYLE INSTRUCTIONS (paste into AI Studio Style box) ===",
        f"{batch['style']} {PAUSE_RULE}",
        "",
        "=== 2. TEXT TO SPEAK (paste into AI Studio Text box) ===",
        "",
    ]
    lines += text_lines(batch["lines"], 0)
    lines += [
        "",
        "=== REFERENCE (do NOT paste) ===",
    ]
    for i, lm in enumerate(batch["lines"], 1):
        lines.append(f"  {i:02d}. {lm['vo_id']} ({lm['speaker']}): {lm['tts_text']}")
        lines.append(f"       HOW IT SHOULD SOUND: {direction_for(lm)}")
    return "\n".join(lines) + "\n"


def speaker_script(group_id, lines_meta, style, size):
    folder = VB._folder_and_style(group_id)[0]
    voice_name = VOICE_BY_GROUP.get(group_id, ("", ""))[0]
    lines = [
        f"SPEAKER BATCH: {group_id}   ({len(lines_meta)} takes -> assets/voice/{folder}/)",
        f"SAVE DOWNLOADED WAV AS: "
        f"{(OUT / 'audio' / (group_id + '_FULL.wav')).as_posix()}",
        f"SUGGESTED VOICE (AI Studio): {voice_name}" if voice_name else "",
        "SUGGESTED LENGTH: ~3 minutes (split with vo_batch.py)",
        "",
        "=== 1. STYLE INSTRUCTIONS (paste into AI Studio Style box) ===",
        f"{style} {PAUSE_RULE}",
        "",
        "=== 2. TEXT TO SPEAK (paste into AI Studio Text box) ===",
        "",
    ]
    lines += text_lines(lines_meta, size)
    lines += [
        "",
        "=== REFERENCE (do NOT paste) ===",
    ]
    for i, lm in enumerate(lines_meta, 1):
        lines.append(f"  {i:02d}. {lm['vo_id']} ({lm['speaker']}): {lm['tts_text']}")
        lines.append(f"       HOW IT SHOULD SOUND: {direction_for(lm)}")
    return "\n".join(lines) + "\n"


def all_in_one_script(batches):
    """One paste-ready file with every missing line, grouped, 4 per block."""
    flat = [lm for batch in batches for lm in batch["lines"]]
    lines = [
        "CALL OF ACARISTAN - ALL 179 MISSING VO LINES (single paste)",
        "",
        "=== 1. STYLE INSTRUCTIONS (paste into AI Studio Style box) ===",
        PAUSE_RULE + " If generating one speaker at a time, use that speaker's voice "
        "listed in the REFERENCE section below; it changes per character.",
        "",
        "=== 2. TEXT TO SPEAK (paste into AI Studio Text box, once) ===",
        "",
    ]
    lines += text_lines(flat, 4)
    lines += [
        "",
        "=== REFERENCE (do NOT paste) ===",
        "Speaker groups in order; each has its own suggested voice. For a single",
        "big WAV the lines still appear in this exact order, so keep the printed",
        "order when checking an AI transcription against TRANSCRIPT.txt.",
        "",
    ]
    for batch in batches:
        voice_name = VOICE_BY_GROUP.get(batch["group_id"], ("", ""))[0]
        lines.append(f"--- {batch['group_id']}  (voice: {voice_name}) ---")
        for lm in batch["lines"]:
            lines.append(f"  {lm['vo_id']} ({lm['speaker']}): {lm['tts_text']}")
            lines.append(f"       HOW IT SHOULD SOUND: {direction_for(lm)}")
        lines.append("")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--speaker", help="only this speaker/group substring")
    ap.add_argument("--no-speaker-scripts", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    batches_dir = out / "batches"
    speakers_dir = out / "speakers"
    audio_dir = out / "audio"
    for d in (batches_dir, speakers_dir, audio_dir):
        d.mkdir(parents=True, exist_ok=True)
    for old in batches_dir.glob("*.txt"):
        old.unlink()
    for old in speakers_dir.glob("*.txt"):
        old.unlink()

    missing = VB._missing_lines()
    if args.speaker:
        needle = args.speaker.upper()
        missing = [r for r in missing
                   if needle in r[1].upper() or needle in VB._group_for(r[0], r[1])]
    if not missing:
        sys.exit("[vo-scripts4] no missing lines to pack")

    grouped = {}
    for vo_id, sp, tx in missing:
        grouped.setdefault(VB._group_for(vo_id, sp), []).append((vo_id, sp, tx))

    batches = []
    transcript = [
        "CALL OF ACARISTAN - VO TRANSCRIPT (batch -> VO id -> exact text)",
        "Use this to check an AI transcription of each downloaded WAV against the",
        "expected lines before running: "
        + 'python tools/vo_batch.py split --out "' + out.as_posix() + '"',
        "",
    ]
    for gid in sorted(grouped):
        folder, style = VB._folder_and_style(gid)
        lines_meta = [{
            "vo_id": vo,
            "speaker": sp,
            "text": tx,
            "tts_text": VB._clean_for_tts(tx),
            "units": voice._speech_units(tx),
            "group_id": gid,
        } for vo, sp, tx in grouped[gid]]
        parts = chunks(lines_meta, max(1, args.batch_size))
        transcript.append(f"=== {gid} -> assets/voice/{folder}/ "
                          f"({len(lines_meta)} lines, {len(parts)} batch(es)) ===")
        for ci, part in enumerate(parts, 1):
            batch_id = f"{gid}_{ci:02d}" if len(parts) > 1 else gid
            batch = {"batch_id": batch_id, "group_id": gid, "folder": folder,
                     "style": style, "lines": part}
            batches.append(batch)
            (batches_dir / f"{batch_id}.txt").write_text(
                batch_script(batch, args.batch_size), encoding="utf-8", newline="\n")
            transcript.append(f"-- {batch_id} --")
            for lm in part:
                transcript.append(f"  {lm['vo_id']} ({lm['speaker']}): {lm['text']}")
                transcript.append(f"       HOW IT SHOULD SOUND: {direction_for(lm)}")
        transcript.append("")
        if not args.no_speaker_scripts:
            (speakers_dir / f"{gid}.txt").write_text(
                speaker_script(gid, lines_meta, style, args.batch_size),
                encoding="utf-8", newline="\n")

    (out / "batches.json").write_text(
        json.dumps({"batches": batches}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8", newline="\n")
    (out / "ALL_IN_ONE.txt").write_text(
        all_in_one_script(batches), encoding="utf-8", newline="\n")
    direction_rows = ["CALL OF ACARISTAN - HOW EACH LINE SHOULD SOUND", ""]
    for batch in batches:
        direction_rows.append(f"=== {batch['batch_id']} ===")
        for lm in batch["lines"]:
            direction_rows.append(f"{lm['vo_id']} ({lm['speaker']}): {lm['text']}")
            direction_rows.append(f"  HOW IT SHOULD SOUND: {direction_for(lm)}")
        direction_rows.append("")
    (out / "DIRECTIONS.txt").write_text(
        "\n".join(direction_rows) + "\n", encoding="utf-8", newline="\n")
    (out / "TRANSCRIPT.txt").write_text(
        "\n".join(transcript) + "\n", encoding="utf-8", newline="\n")
    (out / "README.txt").write_text(f"""CALL OF ACARISTAN - 4-LINE VO SCRIPTS

{len(batches)} batch(es), {sum(len(b['lines']) for b in batches)} missing lines,
{len(grouped)} speaker group(s). Every line is followed by a literal <Pause>.

1. Open https://aistudio.google.com/generate-speech, pick the suggested voice
   for the group (different actor per group), paste the STYLE box from a
   batches/<GROUP>_NN.txt file into Style and the TEXT block into Text. Generate.
   For one big ~3-minute WAV per speaker use speakers/<GROUP>.txt instead.
2. Save the downloaded WAV into {audio_dir.as_posix()}/ using the batch ID as
   the filename (e.g. 03_MARU_01.wav or 03_MARU_FULL.wav).
3. Split the audio into named takes:
     python tools/vo_batch.py split --out "{out.as_posix()}"
   Add --dry-run first to check the silence-island alignment.
4. Register the takes:
     python tools/vo_batch.py sync-manifest
     python tools/build_radio_cache.py
     python tools/voice_audit.py --check

ALL_IN_ONE.txt has all 179 missing lines in one paste-ready Text box,
grouped by speaker, four lines per block, <Pause> after every line. Use it
for a single generation run; use the per-batch or per-speaker files when you
want the splitter to name the takes automatically.

TRANSCRIPT.txt lists the exact expected lines per batch for the AI
transcription / verification step. DIRECTIONS.txt is the same inventory with
a "HOW IT SHOULD SOUND" note on every line. Acting directions are always in
the reference sections, never in the text to speak, so the TTS never reads
them out loud.
""", encoding="utf-8", newline="\n")

    print(f"[vo-scripts4] {len(batches)} batch(es) / "
          f"{sum(len(b['lines']) for b in batches)} lines -> {out.as_posix()}")
    for gid in sorted(grouped):
        print(f"  {gid:18} {len(grouped[gid]):3} lines -> "
              f"{len(chunks(grouped[gid], args.batch_size)):2} batch(es)")


if __name__ == "__main__":
    main()

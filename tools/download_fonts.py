"""Fetch crisp pixel-grid (SIL OFL 1.1) typography faces into assets/fonts/.

Usage:
    python tools/download_fonts.py           # download missing faces
    python tools/download_fonts.py --force   # re-download all
    python tools/download_fonts.py --check   # verify local faces only
"""
from __future__ import annotations

import argparse
import io
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONTS_DIR = ROOT / "assets" / "fonts"

DIRECT_FONTS = (
    (
        "Jersey15-Regular.ttf",
        "https://github.com/google/fonts/raw/main/ofl/jersey15/Jersey15-Regular.ttf",
        "Jersey 15 (Soft Type Project, SIL OFL 1.1) - 15px grid condensed pixel display",
    ),
)

DEPARTURE_ZIP_URL = (
    "https://github.com/rektdeckard/departure-mono/releases/download/v1.500/DepartureMono-1.500.zip"
)
DEPARTURE_TARGET = "DepartureMono-Regular.otf"
DEPARTURE_DESC = "Departure Mono v1.500 (Helena Zhang, SIL OFL 1.1) - 11px grid lo-fi pixel mono"

_FONT_MAGICS = (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf")


def _valid_font(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 16_384:
        return False
    with path.open("rb") as fh:
        head = fh.read(4)
    return head in _FONT_MAGICS


def _download_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "CallOfAcaristan-FontFetch/1.0"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read()


def _write_font_atomic(dst: Path, data: bytes, label: str) -> None:
    if len(data) < 16_384 or data[:4] not in _FONT_MAGICS:
        raise ValueError(f"invalid font payload for {label} ({len(data)} bytes)")
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dst)


def _fetch_departure_mono(dst: Path) -> None:
    raw = _download_bytes(DEPARTURE_ZIP_URL)
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        matches = [
            n for n in zf.namelist()
            if n.replace("\\", "/").lower().endswith("/departuremono-regular.otf")
            or n.lower() == "departuremono-regular.otf"
        ]
        if not matches:
            matches = [n for n in zf.namelist() if n.lower().endswith(".otf")]
        if not matches:
            raise FileNotFoundError("DepartureMono-Regular.otf not found inside release zip")
        data = zf.read(matches[0])
    _write_font_atomic(dst, data, DEPARTURE_ZIP_URL)


def _write_notice() -> None:
    notice = FONTS_DIR / "TYPOGRAPHY_LICENSES.txt"
    lines = [
        "Additional bundled pixel typography faces (SIL Open Font License 1.1):",
        "",
        *[f"- {fname}: {desc}\n  Source: {url}" for fname, url, desc in DIRECT_FONTS],
        f"- {DEPARTURE_TARGET}: {DEPARTURE_DESC}\n  Source: {DEPARTURE_ZIP_URL}",
        "",
    ]
    notice.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only check presence/validity")
    ap.add_argument("--force", action="store_true", help="re-download existing files")
    args = ap.parse_args(argv)

    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    ok = True
    all_specs = list(DIRECT_FONTS) + [(DEPARTURE_TARGET, DEPARTURE_ZIP_URL, DEPARTURE_DESC)]

    if args.check:
        for fname, _url, desc in all_specs:
            present = _valid_font(FONTS_DIR / fname)
            print(f"[{'OK' if present else 'MISSING'}] {fname} - {desc}")
            ok = ok and present
        return 0 if ok else 1

    for fname, url, _desc in DIRECT_FONTS:
        dst = FONTS_DIR / fname
        if _valid_font(dst) and not args.force:
            print(f"[skip] {fname} already present")
            continue
        print(f"[fetch] {fname} <- {url}")
        try:
            _write_font_atomic(dst, _download_bytes(url), url)
        except Exception as exc:
            print(f"[FAIL] {fname}: {exc}")
            return 1

    dep_dst = FONTS_DIR / DEPARTURE_TARGET
    if _valid_font(dep_dst) and not args.force:
        print(f"[skip] {DEPARTURE_TARGET} already present")
    else:
        print(f"[fetch] {DEPARTURE_TARGET} <- {DEPARTURE_ZIP_URL}")
        try:
            _fetch_departure_mono(dep_dst)
        except Exception as exc:
            print(f"[FAIL] {DEPARTURE_TARGET}: {exc}")
            return 1

    _write_notice()
    print("Pixel typography faces ready in", FONTS_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())

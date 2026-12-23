"""Pause/resume for the mixer without the alt-tab deadlock (RPE6 ADAPTER A-014).

Thin compatibility shim delegating to ``engine.audio``'s GIL-free
``SDL2_mixer.dll`` wrapper so legacy callers keep their exact import path.
"""
from engine.audio import (
    mix_pause as pause,
    mix_pause_music as pause_music,
    mix_resume as resume,
    mix_resume_music as resume_music,
)

__all__ = ["pause", "resume", "pause_music", "resume_music"]

"""The episode format, and the steps from stills to upload package.

    SHORT = Short("08_Alex", title="...", title_ro="...", about="...", about_ro="...")

    @SHORT.shot("hook", 2.6)
    def hook(f):                      # f.u seconds into the shot, f.k 0-1, f.t seconds into the film
        f.camera((1, 1.6, 3), (0, 1.3, 0))
        f.depot(night=True)
        f.actor("alex", pose=[(0, "sneak"), (1.2, "gag")], face="worried")

    SHORT.line("01", "hook", .2, "Alex has to be|quiet.", "Alex trebuie sa|taca.")
    SHORT.sfx("hook", 1.2, "m6_tink", .3)

Voice, effects and captions hang on shots, so changing a shot's length moves everything with it.
"""
import hashlib
import json
import math
import subprocess as sp
import sys
import zipfile
from collections import namedtuple
from functools import cached_property

import cv2
import numpy as np
import pygame

from . import captions, cast, checks, gfx, sets, sound

FPS = 30
ROOT = gfx.ROOT
Shot = namedtuple("Shot", "name start seconds draw still allow sky bloom")
Line = namedtuple("Line", "take shot at text ro who turns")
STEPS = ("stills", "rough")


class Short:
    def __init__(self, folder, title, title_ro, about, about_ro, voice=None):
        self.folder, self.name = folder, folder.split("_", 1)[1]
        self.words = {"Title.txt": title, "Title.ro.txt": title_ro, "Description.txt": about, "Description.ro.txt": about_ro}
        self.dest = ROOT / "outputs/Meanwhile" / folder
        self.work = self.dest / "work"
        self.takes = ROOT / "assets/voice/SHORTS" / (voice or folder)
        self.shots, self.lines, self.effects, self.scores = [], [], [], []
        self.cover_at = None

    # ---- building an episode ----
    def shot(self, name, seconds, still=.6, allow=(), sky="day", bloom=.38):
        """still: how far into the shot its approval still is taken. allow: checks this shot waives."""
        if any(s.name == name for s in self.shots):
            raise ValueError(f"two shots are called {name!r}")

        def keep(fn):
            self.shots.append(Shot(name, self.seconds, seconds, fn, still, tuple(allow), sky, bloom))
            return fn
        return keep

    def line(self, take, shot, at, text, ro, who="narrator", turns=None):
        """One recorded take: "01" finds 01.wav or 1.wav. '/' starts a new caption, '|' a new row, '!!' a shout.

        turns: seconds into the take where the caption changes, when the automatic guess is off."""
        self.lines.append(Line(take, shot, at, text, ro, who, turns))

    def sfx(self, shot, at, name, gain, length=99.0, pan=0.0, start=0.0, fade=.005):
        self.effects.append((shot, at, name, gain, length, pan, start, fade))

    def music(self, shot, at, path, gain, length, start=0.0):
        """path: a file under the repo root, or samples such as Score.a."""
        self.scores.append((shot, at, path, gain, length, start))

    def cover(self, shot, at):
        self.cover_at = (shot, at)

    # ---- timing ----
    @property
    def seconds(self):
        return self.shots[-1].start + self.shots[-1].seconds if self.shots else 0.0

    @property
    def frames(self):
        return round(self.seconds * FPS)

    def when(self, shot, at):
        return next(s.start for s in self.shots if s.name == shot) + at

    def shot_at(self, t):
        return next((s for s in reversed(self.shots) if t >= s.start - 1e-6), self.shots[0])

    @cached_property
    def voice(self):
        """(line, start, seconds, samples or None) in time order."""
        out = []
        for n in self.lines:
            file = next((x for name in (n.take, n.take.lstrip("0")) for x in sorted(self.takes.glob(name + ".*"))), None)
            x = sound.level(sound.speech(sound.read(file))) if file else None
            out.append((n, self.when(n.shot, n.at), len(x) / sound.RATE if file else sound.guess(captions.plain(n.text)), x))
        return sorted(out, key=lambda v: v[1])

    def _captions(self, field):
        out = []
        for j, (n, a, d, x) in enumerate(self.voice):
            cues = captions.split(getattr(n, field), a, a + d)
            if x is not None:
                turns = [a, *(a + q for q in n.turns or [sound.pause_near(x, c.end - a) for c in cues[:-1]]), a + d]
                if all(q - p > .3 for p, q in zip(turns, turns[1:])):
                    cues = [c._replace(start=p, end=q) for c, p, q in zip(cues, turns, turns[1:])]
            shot = self.shot_at(a)      # the last words stay up a little longer, but not into the next line or shot
            until = min([a + d + .3, shot.start + shot.seconds] + [v[1] for v in self.voice[j + 1:j + 2]])
            out += cues[:-1] + [cues[-1]._replace(end=max(cues[-1].end, until))]
        return out

    @cached_property
    def cues(self):
        return self._captions("text")

    @cached_property
    def cues_ro(self):
        return self._captions("ro")

    def mouth(self, t, who):
        """-> jaw 0-1 in quarters, and whether this character is talking now."""
        for n, a, d, x in self.voice:
            if n.who == who and a <= t < a + d:
                v = sound.jaw(x, t - a) if x is not None else .5 + .5 * math.sin(23 * t) * math.sin(7.3 * t)
                return round(v * 4) / 4, True
        return 0.0, False

    # ---- picture ----
    def frame(self, i, draw=True):
        """-> (HxWx3 picture or None, log). draw=False runs the scene for the checks only."""
        t = i / FPS
        s = self.shot_at(t)
        f = Frame(self, s, t)
        s.draw(f)
        if f.log["eye"] is None:
            raise ValueError(f"shot {s.name!r} never called f.camera")
        cue = next((c for c in self.cues if c.start <= t < c.end), None)
        f.log["caption"] = cue.rows if cue else None
        if not draw:
            return None, f.log
        gfx.put(f.m)
        pic = pygame.surfarray.make_surface(gfx.shoot(s.sky, s.bloom).transpose(1, 0, 2))
        for paint in f.overlays:
            paint(pic)
        if cue:
            captions.draw(pic, cue, t)
        return pygame.surfarray.array3d(pic).transpose(1, 0, 2), f.log

    def problems(self, step=3):
        logs = [self.frame(i, False)[1] for i in range(0, self.frames, step)]
        voice = [(n.take, a, d) for n, a, d, _ in self.voice]
        missing = [n.take for n, _, _, x in self.voice if x is None]
        return (checks.script(self.cues, voice, self.seconds, missing)
                + checks.picture(logs, {s.name: s.allow for s in self.shots}))

    # ---- sound ----
    def mix(self):
        m = sound.Mix(self.frames / FPS)
        for shot, at, path, gain, length, start in self.scores:
            m.add(sound.read(ROOT / path) if isinstance(path, str) else path, self.when(shot, at), gain, length, start, fade=.06)
        m.duck([(a, d) for _, a, d, _ in self.voice])
        for _, a, _, x in self.voice:
            if x is not None:
                m.add(x, a, fade=.004)
        for shot, at, name, gain, length, pan, start, fade in self.effects:
            x = sound.read(ROOT / "assets/sfx" / f"{name}.ogg")
            m.add(x / max(.01, abs(x).max()), self.when(shot, at), gain, length, start, pan, fade)
        peak = m.save(self.work / "Mix.wav")
        if peak > 1:
            print(f"warning: the mix clips at {peak:.2f}")


class Frame:
    """One moment of one shot. Everything placed through it is also logged for the checks."""

    def __init__(self, short, shot, t):
        self.short, self.t, self.u = short, t, t - shot.start
        self.k, self.i = min(1.0, self.u / shot.seconds), round(t * FPS)
        self.m, self.overlays = gfx.Mesh(), []
        self.log = dict(t=round(t, 3), shot=shot.name, eye=None, look=None, actors=[], props={}, solids=[], signs=[], caption=None)

    def camera(self, eye, look, lens=38, roll=0, mood="day", lum=1.0, lamps=(), shade=.2, **fog):
        """Call first. mood: day, night, alarm or hand (only your own lamps). shade: .2 indoors, about .5 under open sky."""
        gfx.camera(eye, look, lens, roll, **({"fog": (20, 30, 52)} if mood != "day" else {}) | fog)
        gfx.light(look, mood, lum, lamps, shade)
        self.log.update(eye=tuple(eye), look=tuple(look))

    def _pixels(self, p):
        q = gfx.R.project(p)
        return None if q is None else (q[0] * 1080 / gfx.R.w, q[1] * 1080 / gfx.R.w)

    def actor(self, who, pos=(0, 0, 0), yaw=0, pose="relax", face="neutral", gaze=0, look=None, reach=None, id=None, jaw=None,
              rifle=None, outfit=None, head=None, touch=(), still=False, tint=None, hold=1.0):
        """Place a character. -> joints (head, lhand, rhand, chest, pelvis).

        pose: a name, a dict, (name, changes), or beats [(second, pose[, seconds to move])].
        look: world point to face. reach: {"r": point, "l": point} puts hands there.
        hold: 0 to 1, how far the hands have got from the pose to those points.
        head: world point for the head, moving the body to suit. touch: ids it may overlap.
        """
        id = id or who
        talk, speaks = self.short.mouth(self.t, who)
        jaw = talk if jaw is None else round(jaw * 4) / 4
        if face not in ("closed", "yell", "surprised") and cast.blinking(self.t, id):
            face = "closed"
        h = cast.rig(who, face, jaw, gaze, rifle, tuple(sorted((outfit or {}).items())))
        p = cast.act(h, self.u, *pose) if isinstance(pose, list) else cast.pose(h, pose)
        if not still:
            p = cast.alive(p, self.t, id)
        if head:
            pos = tuple(np.add(pos, np.subtract(head, h.pose_world(p, pos, yaw, False)[1]["head"])))
        if look:
            p = cast.look_at(h, p, pos, yaw, look)
        miss = 0.0
        if reach:
            p, miss = cast.reach(h, p, pos, yaw, hold, **reach)
        joints = gfx.R.add_humanoid(h, p, pos, yaw, rifle_on=bool(rifle), tint=tint)
        parts, _, off = h.pose_world(p, pos, yaw, False)
        if who == "sebi":
            M, o = next((q[2], q[3]) for q in parts if q[1] == "head")
            gfx.put(gfx.Mesh().add(cast.beanie(), M, gfx.v_add(o, off)))
        boxes = cast.solids(h, p, pos, yaw)
        self.log["actors"].append(dict(id=id, pos=tuple(pos), pose=p, joints=joints, boxes=boxes, miss=miss, speaks=speaks,
                                       touch=tuple(touch), face=self._face(next(b for b in boxes if b[0] == "head"))))
        return joints

    def _face(self, b):
        """Screen box of a head, or None when it is out of frame."""
        pts = [self._pixels(tuple(np.add(b[1], sum(s * h * np.array(a) for s, h, a in zip(signs, b[3], b[2])))))
               for signs in ((x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1))]
        if None in pts:
            return None
        xs, ys = zip(*pts)
        cx, cy = sum(xs) / 8, sum(ys) / 8
        return (min(xs), min(ys), max(xs), max(ys)) if 0 < cx < 1080 and 0 < cy < 1920 else None

    def prop(self, name, at):
        """Tell the checks where a loose object is, so it cannot jump unnoticed. -> at"""
        self.log["props"][name] = tuple(at)
        return at

    def solid(self, name, centre, size, yaw=0):
        """Tell the checks about something nobody may pass through."""
        self.log["solids"].append(checks.slab(name, centre, size, yaw))

    def must_read(self, name, centre, size):
        """Tell the checks that this sign has to be legible in this shot."""
        x, y, z = centre
        w, h = size[0] / 2, size[1] / 2
        corners = [(x + a * w, y + b * h, z) for a in (-1, 1) for b in (-1, 1)]
        px = [self._pixels(p) for p in corners]
        inside = None not in px and all(20 < a < 1060 and 20 < b < 1900 for a, b in px)
        tall = min(abs(px[0][1] - px[1][1]), abs(px[2][1] - px[3][1])) if None not in px else 0
        self.log["signs"].append((name, [(x + a * w * .8, y, z) for a in (-1, -.5, 0, .5, 1)], tall, inside))

    def depot(self, night=False, cones=True):
        sets.depot(night, cones)
        self.log["solids"] += [checks.slab(*s) for s in sets.DEPOT_SOLIDS]


# ---- steps ----------------------------------------------------------------
def _ff(*a):
    sp.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", *map(str, a)], check=True)


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def report(problems):
    for p in problems:
        print(f"  {p.level:5} {p.t:6.2f}s  {p.shot}: {p.text}  [{p.code}]")
    bad = sum(p.level == "error" for p in problems)
    print(f"checks: {bad} errors, {len(problems) - bad} warnings")
    return bad


def stills(S):
    """One full-size still per shot plus a labelled board."""
    out = S.work / "stills"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("[0-9][0-9]_*.png"):
        old.unlink()
    tiles = []
    for n, s in enumerate(S.shots, 1):
        i = min(S.frames - 1, round((s.start + s.seconds * s.still) * FPS))
        pic = S.frame(i)[0][:, :, ::-1]
        cv2.imwrite(str(out / f"{n:02}_{s.name}.png"), pic)
        t = cv2.copyMakeBorder(cv2.resize(pic, (324, 576), interpolation=cv2.INTER_AREA), 34, 6, 6, 6, cv2.BORDER_CONSTANT,
                               value=(24, 20, 18))
        cv2.putText(t, f"{n} {s.name}  {s.start:.1f}s", (8, 24), 0, .55, (200, 240, 255), 1, cv2.LINE_AA)
        tiles.append(t)
    cols = min(6, len(tiles))
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    board = np.vstack([np.hstack(tiles[k:k + cols]) for k in range(0, len(tiles), cols)])
    cv2.imwrite(str(S.work / "Stills.jpg"), board, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print("wrote", S.work / "Stills.jpg")


def reel(S, lo, hi, w, path):
    """Encode frames lo to hi at width w."""
    gfx.size(w, w * 16 // 9)
    p = sp.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{w * 16 // 9}",
                  "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709,setsar=1", "-colorspace", "bt709",
                  "-color_primaries", "bt709", "-color_trc", "bt709", "-c:v", "libx264", "-preset", "veryfast",
                  "-crf", "15" if w == 1080 else "21", "-pix_fmt", "yuv420p", str(path)], stdin=sp.PIPE)
    try:
        for i in range(lo, hi):
            p.stdin.write(S.frame(i)[0].tobytes())
    finally:
        p.stdin.close()
        code = p.wait()
    if code:
        raise SystemExit("ffmpeg failed")


def film(S, w, out, jobs=3):
    """Render in parallel reels, then join them with the mix."""
    S.mix()
    cuts = [S.frames * k // jobs for k in range(jobs + 1)]
    parts = [S.work / f"reel{k}_{w}.mp4" for k in range(jobs)]
    episode = sys.modules["__main__"].EPISODE
    ps = [sp.Popen([sys.executable, "-m", "tools.shorts_kit", episode, "_reel", str(a), str(b), str(w), str(p)], cwd=ROOT,
                   stdout=sp.DEVNULL) for a, b, p in zip(cuts, cuts[1:], parts)]
    if any([p.wait() for p in ps]):
        raise SystemExit("a reel failed to render")
    (S.work / "reels.txt").write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf8")
    _ff("-f", "concat", "-safe", "0", "-i", S.work / "reels.txt", "-i", S.work / "Mix.wav", "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-af", "volume=6.5dB,alimiter=limit=0.78:attack=4:release=70:level=0:latency=1", "-c:a", "aac",
        "-b:a", "256k", "-movflags", "+faststart", out)
    for p in parts:
        p.unlink()


def verify(S, path, w=1080):
    """Decode the finished file and test what was really written."""
    v, a = json.loads(sp.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]))["streams"]
    assert (v["width"], v["height"], v["r_frame_rate"]) == (w, w * 16 // 9, "30/1"), "wrong video format"
    assert abs(float(a["duration"]) - S.frames / FPS) < .05, "sound and picture have different lengths"
    # Decoded in stereo: ffmpeg's mono fold-down makes a stereo file 3 dB louder than it is.
    pcm = np.frombuffer(sp.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-f", "f32le", "-"]), np.float32)
    assert abs(pcm).max() < 1, "sound clips"
    cap, n, flat = cv2.VideoCapture(str(path)), 0, []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if cv2.resize(f, (90, 160), interpolation=cv2.INTER_AREA).std() < 7:
            flat.append(n)
        n += 1
    assert n == S.frames, f"{n} frames instead of {S.frames}"
    assert not flat, f"blank frames: {flat[:10]}"
    print(f"verified {n} frames, {n / FPS:.1f} s, sound peak {20 * math.log10(max(1e-6, abs(pcm).max())):.1f} dB")


def rough(S):
    out = S.work / "Rough.mp4"
    film(S, 540, out)
    verify(S, out, 540)
    print("wrote", out)


def approve(S, step, note):
    """Record the creator's yes for exactly the file they saw."""
    path = S.work / {"stills": "Stills.jpg", "rough": "Rough.mp4"}[step]
    if not path.exists():
        raise SystemExit(f"make the {step} first")
    book = S.work / "approved.json"
    seen = json.loads(book.read_text(encoding="utf8")) if book.exists() else {}
    seen[step] = dict(sha=_sha(path), note=note)
    book.write_text(json.dumps(seen, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    print(f"{step} approved")


def unapproved(S):
    book = S.work / "approved.json"
    seen = json.loads(book.read_text(encoding="utf8")) if book.exists() else {}
    files = {"stills": "Stills.jpg", "rough": "Rough.mp4"}
    return [s for s in STEPS if s not in seen or seen[s]["sha"] != _sha(S.work / files[s])]


def final(S):
    waiting = unapproved(S)
    if waiting:
        raise SystemExit(f"not approved yet: {', '.join(waiting)}")
    if report(S.problems()):
        raise SystemExit("fix the errors first")
    if S.cover_at is None:
        raise SystemExit("choose a cover frame with SHORT.cover(shot, second)")
    cut = S.work / "Cut.mp4"
    film(S, 1080, cut)
    verify(S, cut)
    gfx.size(1080, 1920)
    cv2.imwrite(str(S.dest / "Cover.jpg"), S.frame(round(S.when(*S.cover_at) * FPS))[0][:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 96])
    texts = {**S.words, f"{S.name}.en.srt": captions.srt(S.cues), f"{S.name}.ro.srt": captions.srt(S.cues_ro)}
    for name, s in texts.items():
        (S.dest / name).write_text(s.rstrip() + "\n", encoding="utf8", newline="\n")
    cut.replace(S.dest / f"{S.name}.mp4")
    files = [f"{S.name}.mp4", "Cover.jpg", *texts]
    bundle = S.dest.parent / f"{S.name}_{S.folder.split('_')[0]}.zip"
    with zipfile.ZipFile(bundle, "w") as z:
        for n in files:
            z.write(S.dest / n, n)
    print("wrote", bundle)

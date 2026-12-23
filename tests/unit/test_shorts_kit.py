"""The Shorts kit must catch the mistakes that used to reach the finished videos."""
import math
import unittest

from tests.unit import _path  # noqa: F401
from tools.shorts_kit import captions, cast, checks, sound
from tools.shorts_kit.score import Score


def actor(who="alex", pos=(0, 0, 0), yaw=0, pose="relax", **over):
    h = cast.rig(who)
    p = cast.pose(h, pose)
    return {**dict(id=who, pos=pos, pose=p, joints=h.pose_world(p, pos, yaw, False)[1], boxes=cast.solids(h, p, pos, yaw),
                   miss=0.0, speaks=False, touch=(), face=(400, 300, 640, 600)), **over}


def log(t=0.0, shot="a", actors=(), eye=(0, 1.5, 3), **over):
    return {**dict(t=t, shot=shot, eye=eye, look=(0, 1, 0), actors=list(actors), props={}, solids=[], signs=[], caption=None),
            **over}


def codes(logs, allow=None):
    return {p.code for p in checks.picture(logs, allow)}


class Checks(unittest.TestCase):
    def test_a_good_frame_is_clean(self):
        table = checks.slab("table", (0, .4, 1.5), (2, .8, .7))
        L = log(actors=[actor(), actor("volkov", (1.2, 0, 0))], solids=[table], caption=("Alex has to be", "quiet."),
                signs=[("dock", [(0, 4, -5)], 90, True)])
        self.assertEqual(codes([L]), set())

    def test_bodies_inside_things(self):
        self.assertIn("clip", codes([log(actors=[actor(), actor("bodi", (.2, 0, 0))])]))
        wall = checks.slab("wall", (0, 1, .1), (3, 2, .2))
        self.assertIn("clip", codes([log(actors=[actor()], solids=[wall])]))
        self.assertNotIn("clip", codes([log(actors=[actor(touch=("wall",))], solids=[wall])]))

    def test_a_turned_box_only_counts_where_it_really_is(self):
        a = checks.slab("a", (0, 0, 0), (2, 1, .1), 45)
        self.assertEqual(checks.depth(a, checks.slab("b", (.6, 0, .6), (.2, .2, .2))), 0)
        self.assertGreater(checks.depth(a, checks.slab("b", (.6, 0, -.6), (.2, .2, .2))), .05)

    def test_props_and_people_that_jump(self):
        move = [log(0, props={"mug": (0, 1, 0)}), log(.1, props={"mug": (1.5, 1, 0)})]
        self.assertIn("teleport", codes(move))
        cut = [log(0, "a", props={"mug": (0, 1, 0)}), log(.1, "b", props={"mug": (.4, 1, 0)})]
        self.assertIn("teleport", codes(cut))
        self.assertNotIn("teleport", codes(cut, {"b": ("teleport",)}))
        self.assertIn("teleport", codes([log(0, actors=[actor()]), log(.1, actors=[actor(pos=(3, 0, 0))])]))

    def test_captions(self):
        self.assertIn("caption_face", codes([log(actors=[actor(face=(350, 1200, 650, 1500))], caption=("Hello there",))]))
        self.assertIn("caption_edge", codes([log(caption=("one", "two", "three", "four", "five"))]))
        for rows in (("Alex has to be", "quiet."), ("He was", "!!NOT."), ("!!WHAT?",)):
            self.assertEqual(codes([log(caption=rows)]), set(), rows)

    def test_signs(self):
        at = [(0, 1.0, -2)]
        self.assertIn("sign", codes([log(signs=[("s", at, 90, False)])]))
        self.assertIn("sign", codes([log(signs=[("s", at, 20, True)])]))
        self.assertIn("sign", codes([log(actors=[actor()], signs=[("s", at, 90, True)])]))

    def test_gliding_feet(self):
        self.assertIn("skate", codes([log(k / 10, actors=[actor(pos=(k * .1, 0, 0))]) for k in range(5)]))

    def test_missed_hand(self):
        self.assertIn("hand_miss", codes([log(actors=[actor(miss=.2)])]))

    def test_stiff_acting_and_lazy_cuts(self):
        still = [log(k / 10, actors=[actor()]) for k in range(20)]
        self.assertIn("stiff", codes(still))
        lively = [log(k / 10, actors=[actor(pose="relax" if k < 10 else "surrender")]) for k in range(20)]
        self.assertNotIn("stiff", codes(lively))
        same = codes([*still, *[log(2 + k / 10, "b", [actor()]) for k in range(20)]])
        self.assertLessEqual({"same_pose", "jump_cut"}, same)
        fresh = codes([*lively, *[log(2 + k / 10, "b", [actor(pose="crossed" if k < 9 else "despair")], (3, 1.5, .5))
                                  for k in range(20)]])
        self.assertFalse({"same_pose", "jump_cut", "stiff"} & fresh)

    def test_script(self):
        cue = captions.Cue(0, .2, ("much too fast to read",))
        got = {p.code for p in checks.script([cue], [("01", 0, 2), ("02", 1, 2)], 2.5, ["03"])}
        self.assertEqual(got, {"caption_fast", "voice_overlap", "voice_cut", "no_take"})


class Characters(unittest.TestCase):
    CAST = ("alex", "volkov", "bodi", "maru", "vasile", "president", "ucilev", "biribel", "george", "sebi")

    def test_joints_are_round(self):
        # Every limb ends in a half barrel round its hinge, so no bend can open a gap.
        for who in self.CAST:
            h = cast.rig(who)
            for key, hinge in cast.HINGE.items():
                V = h._parts[key][0]
                side = 1 if hinge == 0 else -1
                past = max(side * (v[1] - hinge) for v in V)
                deep = max(abs(v[2]) for v in V if abs(v[1] - hinge) < 1e-4)
                self.assertGreater(past, .035, (who, key))
                self.assertAlmostEqual(past, deep, 2, (who, key))

    def test_round_surfaces_face_outward(self):
        # An inward face is not drawn, which looks like a hole in the joint.
        h = cast.rig("alex")
        for key, hinge in cast.HINGE.items():
            V, F = h._parts[key]
            side = 1 if hinge == 0 else -1
            for f in F:
                P = [V[i] for i in f[0]]
                mid = [sum(p[i] for p in P) / len(P) for i in range(3)]
                if side * (mid[1] - hinge) < .02 or abs(mid[0]) > .03:
                    continue
                a, b = ([P[k][i] - P[0][i] for i in range(3)] for k in (1, 2))
                n = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
                self.assertGreater(n[1] * (mid[1] - hinge) + n[2] * mid[2], 0, key)

    def test_leaning_keeps_the_hips_inside_the_jacket(self):
        # Nothing on the hips may stick out behind the torso's back edge when the body tips.
        for who in self.CAST:
            h = cast.rig(who)
            V = h._parts["pelvis"][0]
            self.assertLess(max(math.hypot(y, z) for x, y, z in V if y > 1e-6), .127, who)

    def test_walks_keep_their_feet_planted(self):
        for who in ("alex", "volkov", "bodi"):
            for style in cast.GAITS:
                path = ((0, 0, 0), (2.4, 0, 0), None, style)
                total, logs = cast.steps(who, *path)[-1], []
                for k in range(int(total * 15) + 1):
                    pos, yaw, p = cast.walk(who, k / 15, *path)
                    logs.append(log(k / 15, actors=[actor(who, pos, yaw, p)]))
                self.assertNotIn("skate", codes(logs), (who, style))
                self.assertAlmostEqual(logs[-1]["actors"][0]["pos"][0], 2.4, 2)

    def test_walks_have_no_snaps(self):
        for style in cast.GAITS:
            path = ((0, 0, 0), (2.4, 0, 0), None, style)
            poses = [cast.walk("alex", k / 60, *path)[2] for k in range(int(cast.steps("alex", *path)[-1] * 60) + 6)]
            self.assertLess(max(abs(p[k] - q[k]) for p, q in zip(poses, poses[1:]) for k in p), 12, style)

    def test_every_pose_solves_for_everyone(self):
        for who in self.CAST:
            h = cast.rig(who)
            for name in cast.KIT_POSES:
                self.assertTrue(all(abs(v) < 400 for v in cast.pose(h, name).values()), (who, name))

    def test_unknown_pose_words_are_refused(self):
        h = cast.rig("alex")
        with self.assertRaises(KeyError):
            cast.pose(h, dict(head_r=5))
        with self.assertRaises(KeyError):
            cast.pose(h, "moonwalk")

    def test_reach_reports_a_miss(self):
        h = cast.rig("alex")
        p = cast.pose(h, "relax")
        self.assertLess(cast.reach(h, p, (0, 0, 0), 0, r=(.2, 1.1, .35))[1], .02)
        self.assertGreater(cast.reach(h, p, (0, 0, 0), 0, r=(2, 1, 2))[1], .5)

    def test_beats_hold_then_arrive(self):
        h = cast.rig("alex")
        beats = [(0, "relax"), (1, "surrender", .3)]
        self.assertEqual(cast.act(h, .9, *beats)["lsh_r"], cast.pose(h, "relax")["lsh_r"])
        self.assertAlmostEqual(cast.act(h, 1.4, *beats)["lsh_r"], cast.pose(h, "surrender")["lsh_r"], 3)


class Words(unittest.TestCase):
    def test_cues_fill_the_line_in_order(self):
        cues = captions.split("Alex has to be|quiet/for twenty|!!SECONDS", 1, 4)
        self.assertEqual((cues[0].start, round(cues[-1].end, 6), len(cues)), (1, 4, 2))
        self.assertEqual(cues[0].end, cues[1].start)
        self.assertEqual(captions.plain("a|b/!!c"), "a b c")
        self.assertIn("00:00:01,000 -->", captions.srt(cues))
        self.assertNotIn("!!", captions.srt(cues))

    def test_silence_round_a_take_is_cut(self):
        import numpy as np
        x = np.zeros(sound.RATE * 3, np.float32)
        x[sound.RATE:sound.RATE * 2] = np.sin(np.arange(sound.RATE) * .05)
        self.assertAlmostEqual(len(sound.speech(x)) / sound.RATE, 1.17, 1)


class Lettering(unittest.TestCase):
    def test_signs_are_not_mirrored(self):
        try:
            from tools.shorts_kit import gfx
        except SystemExit:
            self.skipTest("no GL")
        gfx.camera((0, 0, 3), (0, 0, 0))
        m = gfx.Mesh()
        gfx.letters(m, "L", 0, 0, 0, 1, (255, 255, 255))
        px = [(gfx.R.project(v), v[1]) for v in m.verts]
        stem = [p[0] for p, y in px if y > .2]
        foot = [p[0] for p, _ in px]
        self.assertLess(max(stem), max(foot) - 1)


class Music(unittest.TestCase):
    def test_stop_leaves_silence_and_late_notes_do_not_crash(self):
        m = Score(2)
        for t in (0, .5, 1.0, 1.95):
            m.note(t, 60, .6, .2, "brass")
            m.cymbal(t)
        m.stop(.7, 1.0)
        rate = sound.RATE
        self.assertEqual(abs(m.a[round(.75 * rate):rate]).max(), 0)
        self.assertGreater(abs(m.a[rate:]).max(), .05)
        self.assertEqual(len(m.a), 2 * rate)


if __name__ == "__main__":
    unittest.main()

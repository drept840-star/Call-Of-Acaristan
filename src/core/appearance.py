"""Character appearance: the cosmetic catalog, the appearance value object,
and the single validator that both the save file and the network use.

KEEP THIS MODULE DEPENDENCY-FREE (stdlib only, no pygame). It is imported by
three places that must never form a cycle:

  * entities.player   - the renderer, which resolves an appearance into RGB
  * net.protocol      - the wire validator, which cleans a peer's appearance
  * missions.arena    - the headless rules, which price and identify items

Same reason core.mapbuilder and core.user_settings stay pygame-free.

THE SECURITY SHAPE OF THIS DATA IS THE POINT. An appearance is a bundle of
catalog *identifiers*, never colours. There is no field anywhere - on disk or
on the wire - that can carry an RGB triple, so a hostile peer cannot paint
itself in arbitrary colours, cannot smuggle a huge payload as a colour, and
cannot make a sprite unreadable-by-design. Unknown identifiers collapse to
the free default. That is why cosmetics can ship before the relay-side
authentication the multiplayer roadmap asks for.

BASE_ROLES and GUN_BASE are the literal values lifted verbatim out of
entities/player.py's draw(). They are the legacy look. A palette or finish
whose override dict is empty therefore renders byte-identically to the sprite
that shipped before customization existed, which is what makes that refactor
provable rather than merely plausible - see tools/smoke_test.py
appearance_default_is_legacy and tools/avatar_parity.py.
"""

# ── Identifiers ─────────────────────────────────────────────────────────

GUN_KEYS = ("os12", "k9", "pistol", "shotgun")
"""The four guns an appearance carries a finish for."""

FINISH_KEY_BY_RIG = {
    # ArenaView/campaign set Player.rig_weapon to these strings; map them to
    # the gun key used in the finish table.
    "pistol": "pistol",
    "os12": "os12",
    "k9_smg": "k9",
    "shotgun": "shotgun",
}

ID_MAX = 32
"""Longest identifier we will read. Anything longer is junk, not a name."""

APPEARANCE_MAX_KEYS = 8
"""A canonical appearance has three keys. A bundle with more than this many
keys is an attempt at junk, so it is rejected whole before any value of it is
read."""

DEFAULT_PALETTE = "pal_olive"
DEFAULT_HEAD = "head_kevlar"
DEFAULT_FINISH_ID = "%s_standard"

# ── The legacy look, as data ────────────────────────────────────────────

BASE_ROLES = {
    # entities/player.py draw() literals, by name. The line numbers are where
    # the value came from, so a future edit to the sprite has to be made here
    # too or the two will drift apart.
    "uniform": (60, 70, 50),        # core.config.C_PLAYER_UNIFORM; :354 :488 :495
    "skin": (210, 180, 140),        # core.config.C_PLAYER_SKIN;   :502 :859
    "helmet": (30, 35, 28),         # :848
    "helmet_arc": (50, 58, 42),     # :851
    "helmet_rim": (44, 50, 38),     # new: only the added head gear reads this
    "eyes": (30, 20, 10),           # :863
    "kevlar": (50, 52, 56),         # :367
    "kevlar_edge": (28, 30, 32),    # :368
    "kevlar_line": (25, 27, 30),    # :374
    "kevlar_ridge": (38, 40, 44),   # :386
}

# No palette may touch these. Skintone is not a costume choice: letting a
# "colour scheme" recolor the face would let cosmetics encode a racial read of
# the character, and a shop full of "lighter" and "darker" faces is not a shop
# anyone wants to maintain. The key stays in the resolved map so that a later,
# explicit, separately-priced face tier can be added without touching the
# renderer.
NON_PALETTE_ROLES = ("skin",)

GUN_BASE = {
    # One entry per distinct literal in the corresponding draw block.
    "os12": {                        # player.py:509-682
        "receiver": (38, 36, 32),      # :531
        "cover": (58, 56, 52),         # :539
        "cover_edge": (22, 20, 18),    # :540
        "wood": (110, 70, 40),         # :548 :651 :674
        "wood_edge": (75, 48, 28),     # :549 :655 :679
        "barrel": (70, 68, 64),        # :557
        "muzzle": (50, 48, 44),        # :564 :663
        "groove": (35, 33, 30),        # :568 :573
        "bore": (8, 8, 10),            # :578
        "front_sight": (45, 43, 40),   # :584
        "mag": (28, 27, 24),           # :635
        "mag_edge": (16, 15, 13),      # :636
        "mag_ridge": (20, 19, 17),     # :643
    },
    "k9": {                          # player.py:684-781
        "receiver": (22, 25, 25),        # :710
        "receiver_edge": (72, 88, 82),   # :711
        "receiver_shine": (105, 126, 116),  # :712
        "can": (36, 40, 40),           # :723
        "can_shine": (96, 112, 104),   # :724
        "bore": (6, 8, 8),             # :727
        "stock": (62, 70, 66),         # :734
        "stock_knob": (38, 44, 42),    # :735
        "grip": (28, 30, 30),          # :742
        "grip_shine": (92, 100, 96),   # :743
        "mag": (20, 22, 22),           # :778
        "mag_edge": (76, 88, 82),      # :779
        "mag_line": (36, 40, 38),      # :780
    },
    "pistol": {                      # player.py:783-843
        "frame": (24, 25, 27),         # :805
        "slide": (52, 55, 58),         # :813
        "slide_edge": (12, 13, 15),    # :814
        "barrel": (70, 74, 78),        # :820
        "bore": (8, 8, 10),            # :823
        "grip": (18, 19, 20),          # :831 :838
        "optic": (180, 35, 35),        # :843
    },
    "shotgun": {                     # weapon_rig.draw_shotgun; drew from the OS-12's roles
        "receiver": (38, 36, 32),
        "cover_edge": (22, 20, 18),
        "wood": (110, 70, 40),
        "wood_edge": (75, 48, 28),
        "barrel": (70, 68, 64),
        "muzzle": (50, 48, 44),
        "groove": (35, 33, 30),
        "front_sight": (45, 43, 40),
        "bore": (8, 8, 10),
    },
}

# ── Catalog ─────────────────────────────────────────────────────────────
# Every entry is {name, price, desc} plus the colour overrides it grants.
# Price 0 means free, which means owned from the first run.

PALETTES = {
    "pal_olive": {
        "name": "Olive Drab", "price": 0,
        "desc": "Standard IPA field issue. What you start in.",
        "roles": {},
    },
    "pal_coyote": {
        "name": "Coyote Tan", "price": 120,
        "desc": "Dust-coloured rig for the southern districts.",
        "roles": {
            "uniform": (122, 102, 72), "helmet": (74, 60, 42),
            "helmet_arc": (100, 84, 60), "helmet_rim": (88, 72, 50),
            "eyes": (40, 28, 18), "kevlar": (78, 66, 48),
            "kevlar_edge": (48, 40, 28), "kevlar_line": (42, 35, 25),
            "kevlar_ridge": (60, 50, 36),
        },
    },
    "pal_krap": {
        "name": "KRAP Slate", "price": 150,
        "desc": "Enemy issue. Wearing it is a statement.",
        "roles": {
            "uniform": (55, 65, 80), "helmet": (26, 32, 42),
            "helmet_arc": (44, 54, 70), "helmet_rim": (38, 46, 60),
            "eyes": (16, 20, 26), "kevlar": (44, 50, 62),
            "kevlar_edge": (24, 28, 36), "kevlar_line": (20, 24, 30),
            "kevlar_ridge": (34, 40, 50),
        },
    },
    "pal_winter": {
        "name": "Winterfall", "price": 180,
        "desc": "Pale over-whites for the northern yards.",
        "roles": {
            "uniform": (204, 212, 222), "helmet": (164, 174, 186),
            "helmet_arc": (222, 230, 240), "helmet_rim": (132, 142, 154),
            "eyes": (26, 28, 34), "kevlar": (46, 52, 62),
            "kevlar_edge": (24, 28, 34), "kevlar_line": (22, 24, 30),
            "kevlar_ridge": (88, 138, 188),
        },
    },
    "pal_noir": {
        "name": "Noir", "price": 220,
        "desc": "Unmarked black. Quietly not regulation.",
        "roles": {
            "uniform": (28, 30, 35), "helmet": (16, 18, 22),
            "helmet_arc": (52, 56, 66), "helmet_rim": (36, 40, 46),
            "eyes": (12, 12, 14), "kevlar": (44, 48, 56),
            "kevlar_edge": (14, 16, 20), "kevlar_line": (10, 11, 13),
            "kevlar_ridge": (144, 34, 40),
        },
    },
    "pal_rust": {
        "name": "Rust Plate", "price": 260,
        "desc": "Oxidised red-brown off the foundry weld-line.",
        "roles": {
            "uniform": (110, 58, 40), "helmet": (62, 32, 24),
            "helmet_arc": (92, 50, 36), "helmet_rim": (78, 42, 30),
            "eyes": (30, 14, 10), "kevlar": (74, 42, 34),
            "kevlar_edge": (44, 24, 18), "kevlar_line": (38, 20, 16),
            "kevlar_ridge": (58, 32, 26),
        },
    },
    "pal_jungle": {
        "name": "Jungle Breakup", "price": 300,
        "desc": "Deep green with a darker shell plate.",
        "roles": {
            "uniform": (46, 72, 44), "helmet": (24, 40, 24),
            "helmet_arc": (40, 62, 38), "helmet_rim": (34, 52, 32),
            "eyes": (18, 22, 14), "kevlar": (36, 52, 36),
            "kevlar_edge": (20, 30, 20), "kevlar_line": (16, 26, 16),
            "kevlar_ridge": (28, 42, 28),
        },
    },
    "pal_parade": {
        "name": "Parade Dress", "price": 380,
        "desc": "Dress navy with a gilt crest. Loud on purpose.",
        "roles": {
            "uniform": (24, 42, 88), "helmet": (16, 26, 54),
            "helmet_arc": (218, 178, 58), "helmet_rim": (232, 194, 72),
            "eyes": (10, 12, 20), "kevlar": (22, 34, 64),
            "kevlar_edge": (10, 16, 30), "kevlar_line": (8, 14, 26),
            "kevlar_ridge": (218, 178, 58),
        },
    },
}

HEADGEARS = {
    "head_kevlar": {
        "name": "Kevlar Lid", "price": 0,
        "desc": "The issued shell. The original silhouette.",
    },
    "head_peaked_cap": {
        "name": "Peaked Cap", "price": 180,
        "desc": "Officer's cover with a stiff peak.",
    },
    "head_beret": {
        "name": "Beret", "price": 220,
        "desc": "Pulled to one side. No helmet at all.",
    },
    "head_balaclava": {
        "name": "Balaclava", "price": 260,
        "desc": "Wool over the whole head, eyes left out.",
    },
    "head_goggles": {
        "name": "Ballistic Goggles", "price": 320,
        "desc": "Shell plus a strap band and two lenses.",
    },
    "head_heavy_helmet": {
        "name": "Heavy Helmet", "price": 420,
        "desc": "The big one. Rim, and a night-vision mount.",
    },
}

FINISHES = {
    # ── OS 12 ──
    "os12_standard": {"name": "Issue", "price": 0, "gun": "os12",
                      "desc": "Wood and worn steel, as it left the rack.",
                      "roles": {}},
    "os12_woodland": {"name": "Woodland Cerakote", "price": 140, "gun": "os12",
                      "desc": "Green receiver, original wood furniture.",
                      "roles": {"receiver": (62, 78, 50), "cover": (74, 92, 60),
                                "cover_edge": (26, 32, 22), "mag": (32, 36, 30),
                                "mag_edge": (16, 19, 14), "mag_ridge": (22, 26, 20)}},
    "os12_blued": {"name": "Blued Steel", "price": 180, "gun": "os12",
                   "desc": "Deep gunsteel blue across the works.",
                   "roles": {"receiver": (46, 62, 92), "cover": (64, 86, 124),
                             "cover_edge": (18, 22, 32), "barrel": (58, 76, 110),
                             "muzzle": (32, 42, 62), "groove": (22, 28, 42),
                             "front_sight": (140, 162, 196), "bore": (6, 7, 10),
                             "mag": (30, 38, 54), "mag_edge": (14, 18, 26),
                             "mag_ridge": (22, 28, 38)}},
    "os12_sandpoly": {"name": "Sand Poly", "price": 240, "gun": "os12",
                      "desc": "Desert polymer furniture and receiver.",
                      "roles": {"receiver": (178, 156, 112), "cover": (196, 176, 134),
                                "cover_edge": (92, 82, 64), "wood": (166, 144, 102),
                                "wood_edge": (112, 96, 66), "barrel": (34, 36, 40),
                                "muzzle": (26, 28, 32), "groove": (18, 20, 24),
                                "mag": (152, 132, 92), "mag_edge": (92, 80, 56),
                                "mag_ridge": (128, 110, 76)}},
    "os12_crimson": {"name": "Crimson", "price": 320, "gun": "os12",
                     "desc": "Blood-red furniture over a dark receiver.",
                     "roles": {"receiver": (28, 30, 34), "cover": (146, 26, 34),
                               "cover_edge": (44, 12, 16), "wood": (158, 28, 36),
                               "wood_edge": (88, 16, 22), "mag": (36, 24, 26),
                               "mag_edge": (18, 12, 14), "mag_ridge": (120, 24, 30)}},
    "os12_goldleaf": {"name": "Gold Leaf", "price": 600, "gun": "os12",
                      "desc": "Gilt lockup. Purely decorative, purely expensive.",
                      "roles": {"receiver": (212, 168, 52), "cover": (238, 198, 86),
                                "cover_edge": (120, 90, 24), "wood": (64, 28, 20),
                                "wood_edge": (38, 16, 12), "barrel": (32, 34, 38),
                                "muzzle": (24, 26, 30), "groove": (18, 20, 24),
                                "front_sight": (246, 214, 116), "mag": (28, 30, 34),
                                "mag_edge": (212, 168, 52), "mag_ridge": (164, 126, 36)}},
    # ── K-9 ──
    "k9_standard": {"name": "Issue", "price": 0, "gun": "k9",
                    "desc": "Suppressed black, as the unit issues it.",
                    "roles": {}},
    "k9_arctic": {"name": "Arctic White", "price": 160, "gun": "k9",
                  "desc": "Pale winter coating over the whole PDW.",
                  "roles": {"receiver": (214, 222, 232), "receiver_edge": (148, 162, 180),
                            "receiver_shine": (244, 248, 255), "can": (196, 206, 218),
                            "can_shine": (72, 194, 242), "stock": (186, 196, 208),
                            "stock_knob": (42, 48, 56), "grip": (28, 32, 38),
                            "grip_shine": (72, 194, 242), "mag": (34, 38, 46),
                            "mag_edge": (148, 162, 180), "mag_line": (72, 194, 242)}},
    "k9_gunmetal": {"name": "Gunmetal", "price": 180, "gun": "k9",
                    "desc": "Cool grey with a bright edge highlight.",
                    "roles": {"receiver": (96, 104, 116), "receiver_edge": (152, 162, 176),
                              "receiver_shine": (204, 212, 224), "can": (54, 60, 70),
                              "can_shine": (132, 142, 156), "grip": (26, 28, 34),
                              "grip_shine": (224, 164, 54), "mag": (36, 40, 48),
                              "mag_edge": (120, 130, 144), "mag_line": (224, 164, 54)}},
    "k9_olivepoly": {"name": "Olive Poly", "price": 240, "gun": "k9",
                     "desc": "Green polymer, matched to an Olive Drab rig.",
                     "roles": {"receiver": (74, 90, 58), "receiver_edge": (118, 136, 94),
                               "receiver_shine": (164, 168, 158), "can": (30, 32, 34),
                               "can_shine": (84, 90, 86), "stock": (78, 92, 62),
                               "stock_knob": (44, 52, 36), "grip": (132, 114, 78),
                               "grip_shine": (168, 154, 86), "mag": (34, 36, 34),
                               "mag_edge": (104, 116, 84), "mag_line": (168, 154, 86)}},
    "k9_vandal": {"name": "Vandal", "price": 320, "gun": "k9",
                  "desc": "Red slash over bare black.",
                  "roles": {"receiver": (24, 26, 32), "receiver_edge": (196, 28, 42),
                            "receiver_shine": (236, 60, 74), "can": (22, 24, 28),
                            "can_shine": (196, 28, 42), "grip": (18, 20, 24),
                            "grip_shine": (228, 44, 58), "mag": (24, 26, 30),
                            "mag_edge": (228, 44, 58), "mag_line": (196, 28, 42)}},
    "k9_goldleaf": {"name": "Gold Leaf", "price": 600, "gun": "k9",
                    "desc": "Gilt PDW. The expensive way to be seen.",
                    "roles": {"receiver": (216, 172, 52), "receiver_edge": (244, 212, 108),
                              "receiver_shine": (250, 228, 146), "can": (22, 24, 28),
                              "can_shine": (216, 172, 52), "stock": (216, 172, 52),
                              "stock_knob": (24, 26, 30), "grip": (20, 22, 26),
                              "grip_shine": (216, 172, 52), "mag": (24, 26, 30),
                              "mag_edge": (246, 214, 114), "mag_line": (216, 172, 52)}},
    # ── Fallow 12 shotgun ──
    "shotgun_standard": {"name": "Issue", "price": 0, "gun": "shotgun",
                         "desc": "Walnut and blued steel, straight off the farm.",
                         "roles": {}},
    "shotgun_parkerized": {"name": "Parkerized", "price": 140, "gun": "shotgun",
                           "desc": "Grey phosphate metal, wood left as it was.",
                           "roles": {"receiver": (102, 110, 120), "cover_edge": (40, 44, 50),
                                     "barrel": (86, 94, 104), "muzzle": (64, 70, 78),
                                     "groove": (46, 50, 58), "front_sight": (232, 188, 86)}},
    "shotgun_synthetic": {"name": "Black Synthetic", "price": 200, "gun": "shotgun",
                          "desc": "Polymer stock and fore-end, nothing to rot.",
                          "roles": {"wood": (34, 38, 44), "wood_edge": (18, 20, 24),
                                    "receiver": (68, 76, 86), "cover_edge": (24, 27, 32),
                                    "barrel": (54, 62, 72), "front_sight": (255, 92, 42)}},
    "shotgun_birch": {"name": "Pale Birch", "price": 240, "gun": "shotgun",
                      "desc": "Light birch furniture over dark steel.",
                      "roles": {"wood": (204, 172, 120), "wood_edge": (146, 114, 72),
                                "receiver": (38, 44, 54), "barrel": (30, 35, 44)}},
    "shotgun_crimson": {"name": "Crimson", "price": 320, "gun": "shotgun",
                        "desc": "Red-stained stock and pump.",
                        "roles": {"wood": (142, 28, 34), "wood_edge": (78, 14, 18),
                                  "front_sight": (242, 196, 84)}},
    "shotgun_goldleaf": {"name": "Gold Leaf", "price": 600, "gun": "shotgun",
                         "desc": "Gilt receiver and barrels. Loud before it fires.",
                         "roles": {"receiver": (218, 174, 52), "cover_edge": (124, 94, 24),
                                   "wood": (92, 50, 28), "wood_edge": (54, 28, 14),
                                   "barrel": (28, 32, 40), "muzzle": (218, 174, 52),
                                   "groove": (20, 22, 26), "front_sight": (255, 222, 108)}},
    # ── Pistol ──
    "pistol_standard": {"name": "Issue", "price": 0, "gun": "pistol",
                        "desc": "The service sidearm, matte and worn.",
                        "roles": {}},
    "pistol_parkerized": {"name": "Parkerized", "price": 120, "gun": "pistol",
                          "desc": "Grey phosphate finish, no glare.",
                          "roles": {"frame": (32, 35, 40), "slide": (88, 94, 102),
                                    "slide_edge": (36, 40, 46), "barrel": (136, 142, 150),
                                    "grip": (24, 26, 30), "optic": (132, 240, 164)}},
    "pistol_stainless": {"name": "Stainless", "price": 170, "gun": "pistol",
                         "desc": "Bright polished slide.",
                         "roles": {"frame": (26, 28, 32), "slide": (206, 214, 224),
                                   "slide_edge": (104, 112, 122), "barrel": (224, 232, 242),
                                   "grip": (20, 22, 26), "optic": (224, 48, 48)}},
    "pistol_brasso": {"name": "Brass Frame", "price": 240, "gun": "pistol",
                      "desc": "Warm metal over the whole frame.",
                      "roles": {"frame": (184, 142, 56), "slide": (32, 38, 52),
                                "slide_edge": (18, 22, 32), "barrel": (208, 168, 78),
                                "grip": (88, 50, 26), "optic": (232, 188, 86)}},
    "pistol_redline": {"name": "Redline", "price": 300, "gun": "pistol",
                       "desc": "Black frame, red slide, hot optic.",
                       "roles": {"frame": (22, 24, 28), "slide": (164, 24, 34),
                                 "slide_edge": (60, 12, 18), "barrel": (46, 50, 58),
                                 "grip": (18, 20, 24), "optic": (255, 68, 68)}},
    "pistol_goldleaf": {"name": "Gold Leaf", "price": 600, "gun": "pistol",
                        "desc": "Fully gilt. Matches nothing, goes with anything.",
                        "roles": {"frame": (24, 26, 30), "slide": (220, 174, 52),
                                  "slide_edge": (118, 88, 22), "barrel": (242, 206, 98),
                                  "grip": (224, 214, 194), "optic": (255, 224, 108)}},
}

KIND_BY_PREFIX = (("pal_", "palette"), ("head_", "head"))

FREE_ITEM_IDS = tuple(
    [DEFAULT_PALETTE, DEFAULT_HEAD]
    + [DEFAULT_FINISH_ID % g for g in GUN_KEYS]
)
"""Owned from the first run. Kept in sync with the DEFAULT_* identifiers by
hand deliberately: three constants and a comprehension beats a registry that
has to be built before it can be read."""


def default_appearance():
    """A fresh copy of the default appearance.

    Returned new every call because callers mutate the nested finish dict, and
    a shared module-level default would let one caller repaint everyone else's
    default.
    """
    return {
        "palette": DEFAULT_PALETTE,
        "head": DEFAULT_HEAD,
        "finish": dict((g, DEFAULT_FINISH_ID % g) for g in GUN_KEYS),
    }


DEFAULT = default_appearance()


# ── Identity helpers ────────────────────────────────────────────────────

def item_kind(item_id):
    """'palette' | 'head' | 'finish' | 'os12' | 'k9' | 'pistol' | None.

    A finish's kind is its gun, so the shop can filter a tab by kind without a
    second index.
    """
    if not isinstance(item_id, str):
        return None
    for prefix, kind in KIND_BY_PREFIX:
        if item_id.startswith(prefix):
            return kind
    if item_id in FINISHES:
        return FINISHES[item_id]["gun"]
    return None


def price_of(item_id):
    """Catalog price, or None when the id is not in any catalog."""
    if not isinstance(item_id, str):
        return None
    for table in (PALETTES, HEADGEARS, FINISHES):
        if item_id in table:
            return int(table[item_id]["price"])
    return None


def item_label(item_id):
    """Display name, or the id itself when unknown."""
    for table in (PALETTES, HEADGEARS, FINISHES):
        if item_id in table:
            return table[item_id]["name"]
    return str(item_id)


def item_desc(item_id):
    for table in (PALETTES, HEADGEARS, FINISHES):
        if item_id in table:
            return table[item_id]["desc"]
    return ""


def is_known(item_id):
    return (item_id in PALETTES or item_id in HEADGEARS
            or item_id in FINISHES)


# ── The single validator ────────────────────────────────────────────────

def make(palette=None, head=None, finish=None):
    """Build a normalized appearance from three loose inputs."""
    raw = {"palette": palette, "head": head, "finish": finish}
    return normalize(raw)


def normalize(raw):
    """Coerce anything into a valid appearance. NEVER RAISES.

    One validator serves both callers - the save file and the network - because
    the second rule set would be the first one that drifts. The contract:
    anything we do not recognise becomes the free default for that slot, and a
    bundle that is malformed at the top level is rejected whole rather than
    picked apart.
    """
    try:
        if not isinstance(raw, dict):
            return default_appearance()
        # Reject junk before reading any of its values: a peer that sends a
        # thousand keys is not being inspected, it is being refused.
        if len(raw) > APPEARANCE_MAX_KEYS:
            return default_appearance()

        out = default_appearance()

        pal = _known_id(raw.get("palette"), PALETTES, DEFAULT_PALETTE)
        out["palette"] = pal

        head = _known_id(raw.get("head"), HEADGEARS, DEFAULT_HEAD)
        out["head"] = head

        fin = raw.get("finish")
        if isinstance(fin, dict) and len(fin) <= len(GUN_KEYS):
            for gun in GUN_KEYS:
                want = DEFAULT_FINISH_ID % gun
                fid = _known_id(fin.get(gun), FINISHES, want)
                # A finish bought for the wrong gun is a junk value, not a
                # legal one: os12_blued cannot be worn on the K-9.
                if fid != want and FINISHES[fid]["gun"] != gun:
                    fid = want
                out["finish"][gun] = fid
        return out
    except Exception:
        # Nothing in here is allowed to take a match, a save load, or a render
        # down with it. Same rule the protocol validators follow.
        return default_appearance()


def _known_id(value, table, fallback):
    """Truncate, then test membership in the catalog.

    Membership rather than shape or range: an identifier is valid if and only
    if we sell it. That is what makes an arbitrary colour unrepresentable.
    """
    if not isinstance(value, str):
        return fallback
    value = value[:ID_MAX]
    return value if value in table else fallback


# ── Resolution ──────────────────────────────────────────────────────────

def key_of(app):
    """A cheap canonical string for an appearance.

    Used as the "has this sprite's look changed?" comparison by the arena view,
    which caches one Player per slot and reuses those slots as humans join and
    leave. Comparing dicts is O(n) and awkward to store; this is one str.
    """
    a = normalize(app)
    f = a["finish"]
    return "%s|%s|%s|%s|%s|%s" % (a["palette"], a["head"],
                                  f["os12"], f["k9"], f["pistol"], f["shotgun"])


def resolve(app):
    """Turn an appearance into the RGB role maps the renderer reads.

    Returns {"palette", "head", "finish", "rigs": {gun: {role: rgb}}}. The top
    level carries the resolved body roles; "rigs" carries one merged dict per
    gun. Values are plain tuples so nothing here needs pygame.
    """
    a = normalize(app)
    roles = dict(BASE_ROLES)
    # A palette declares only what it changes. An empty override map - which
    # is exactly pal_olive, the legacy look - therefore yields BASE_ROLES
    # untouched, and the sprite is the one that shipped before this existed.
    for role, rgb in PALETTES[a["palette"]]["roles"].items():
        if role in NON_PALETTE_ROLES:
            continue          # enforced here, not merely documented
        roles[role] = tuple(rgb)

    rigs = {}
    for gun in GUN_KEYS:
        merged = dict(GUN_BASE[gun])
        for role, rgb in FINISHES[a["finish"][gun]]["roles"].items():
            if role in merged:
                merged[role] = tuple(rgb)
        rigs[gun] = merged

    return {"palette": a["palette"], "head": a["head"],
            "finish": a["finish"], "rigs": rigs, **roles}


def catalog_rows(kind):
    """[(item_id, entry)] for one shop tab, cheapest first, defaults marked.

    kind is 'palette', 'head', or a gun key.
    """
    if kind == "palette":
        table, defaults = PALETTES, (DEFAULT_PALETTE,)
    elif kind == "head":
        table, defaults = HEADGEARS, (DEFAULT_HEAD,)
    else:
        table = dict((i, e) for i, e in FINISHES.items() if e["gun"] == kind)
        defaults = (DEFAULT_FINISH_ID % kind,)
    rows = sorted(table.items(), key=lambda kv: (kv[1]["price"], kv[0]))
    return [(i, e, i in defaults) for i, e in rows]

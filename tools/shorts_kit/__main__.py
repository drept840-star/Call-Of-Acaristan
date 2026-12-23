import importlib
import sys

from . import short

EPISODE, COMMAND, *REST = [*sys.argv[1:], "", ""][:max(2, len(sys.argv) - 1)]
if not EPISODE or COMMAND not in ("stills", "rough", "check", "approve", "final", "_reel"):
    raise SystemExit(importlib.import_module("tools.shorts_kit").__doc__)
S = importlib.import_module(f"tools.shorts_kit.episodes.{EPISODE}").SHORT
S.work.mkdir(parents=True, exist_ok=True)
if COMMAND == "stills":
    short.stills(S)
    short.report(S.problems())
elif COMMAND == "rough":
    short.report(S.problems())
    short.rough(S)
elif COMMAND == "check":
    sys.exit(bool(short.report(S.problems())))
elif COMMAND == "approve":
    if len(REST) != 2 or REST[0] not in short.STEPS or not REST[1].strip():
        raise SystemExit('usage: approve stills|rough "what the creator said"')
    short.approve(S, *REST)
elif COMMAND == "final":
    short.final(S)
else:
    lo, hi, w, path = REST
    short.reel(S, int(lo), int(hi), int(w), path)

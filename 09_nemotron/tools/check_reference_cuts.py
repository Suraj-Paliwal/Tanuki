"""Checks the offline reference cuts against the live controller (M5-002).

    python tools/check_reference_cuts.py --data-root <dir>

Two checks, both reading only:

1. Committed: every dialogue attempt in which the iPad committed an encouragement is a
   known answer. analyse_reference.cut() at that trial's threshold, on the same recorded
   events, must give the committed deadline.
2. Replay (both directions, R47-F04): every attempt's recorded inputs are replayed through
   the live controller as a dialogue trial at 0.5, 1.0 and 2.0 s (tools/replay_reference.mjs,
   needs Node). The offline cut must match each replayed commitment, and must be none where
   the replay committed nothing.

Fails (exit 1) on any mismatch above 1 ms, or if there is no case at all.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import analyse_reference as ar  # noqa: E402
import scoring  # noqa: E402


def check(data_root: Path) -> tuple[list[dict], list[str]]:
    cases, skipped = [], []
    for tfile in sorted(Path(data_root).glob("*/trials/*/*/trial.json")):
        where = "/".join(tfile.parts[-5:-1])
        try:
            trial = json.loads(tfile.read_text(encoding="utf-8")).get("trial", {})
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            skipped.append(f"{where}: unreadable ({e.__class__.__name__})")
            continue
        if trial.get("type") != "dialogue":
            continue
        committed = [c for c in trial.get("candidates") or [] if c.get("committed_at") is not None]
        if not committed:
            skipped.append(f"{where}: no encouragement committed")
            continue
        end = scoring.recall_end(trial)
        got = ar.cut(trial, trial["threshold_s"], end)
        live = committed[0]["deadline"]
        cases.append({"attempt": where, "threshold_s": trial["threshold_s"], "live": live, "offline": got["cut"],
                      "reason": got["reason"], "ok": got["cut"] is not None and abs(got["cut"] - live) <= 0.001})
    return cases, skipped


def replay(data_root: Path) -> tuple[list[dict], list[str]]:
    """Offline cuts against the controller replay of every recorded attempt."""
    try:
        res = subprocess.run(["node", str(ROOT / "tools" / "replay_reference.mjs"), str(data_root)],
                             capture_output=True, text=True, encoding="utf-8", check=True)
    except (OSError, subprocess.CalledProcessError) as e:
        return [], [f"replay could not run: {e}"]
    rows, problems = [], []
    for r in json.loads(res.stdout):
        tfile = Path(data_root) / r["attempt"] / "trial.json"
        trial = json.loads(tfile.read_text(encoding="utf-8")).get("trial", {})
        end = scoring.recall_end(trial)
        for th, live in r["replay"].items():
            got = ar.cut(trial, float(th), end)["cut"]
            ok = (got is None and live is None) or (got is not None and live is not None and abs(got - live) <= 0.001)
            rows.append({"attempt": r["attempt"], "threshold_s": float(th), "live": live, "offline": got, "ok": ok})
    return rows, problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-root", required=True, type=Path)
    args = ap.parse_args(argv)
    cases, skipped = check(args.data_root)
    for c in cases:
        off = "none" if c["offline"] is None else f"{c['offline']:.4f}"
        print(f"{'ok  ' if c['ok'] else 'FAIL'} {c['attempt']}  {c['threshold_s']} s  live {c['live']:.4f}  offline {off}  ({c['reason']})")
    for s in skipped:
        print(f"     {s}")
    bad = [c for c in cases if not c["ok"]]
    print(f"{len(cases) - len(bad)} of {len(cases)} committed encouragements reproduced")
    rows, problems = replay(args.data_root)
    fmt = lambda v: "none" if v is None else f"{v:.4f}"                    # noqa: E731
    for r in rows:
        if not r["ok"]:
            print(f"FAIL replay {r['attempt']}  {r['threshold_s']} s  live {fmt(r['live'])}  offline {fmt(r['offline'])}")
    rbad = [r for r in rows if not r["ok"]]
    print(f"{len(rows) - len(rbad)} of {len(rows)} replayed attempt-thresholds agree "
          f"({sum(r['live'] is not None for r in rows)} with a commitment, {sum(r['live'] is None for r in rows)} without)")
    for p in problems:
        print(f"     {p}")
    ok = cases and not bad and rows and not rbad and not problems
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

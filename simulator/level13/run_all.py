#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Batch runner for the Afghanistan level: run every persona for
many seeded games and aggregate. Mirrors simulator/level2/run_all.py in
structure (one worker per strategy, deterministic seeds), adapted to
level 13's sim.summarize() API (no strategy files in this level).

Usage:
  python3 run_all.py --games-per-strategy 12500 --out run_all_5k.json
  python3 run_all.py --quick   # 6 reasonable personas x 200 games

Each strategy gets games with deterministic seeds (seed base 0, the same
as run_all_3k.json), so runs are comparable with the baseline. Only
aggregates are kept; no per-game histories.

Output run_all_5k.json: 6 reasonable personas x 12,500 games = 75,000
reasonable games, plus no_cards / random control groups (not counted in
the reasonable aggregate).
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import sim

STRATEGIES = sim.REASONABLE + ["no_cards", "random"]


def run_one(args):
    """Run one strategy for N games. Returns its sim.summarize() dict."""
    strategy, games, seed = args
    return sim.summarize(strategy, games, seed)


def main():
    ap = argparse.ArgumentParser(description="第 13 关阿富汗全量运行")
    ap.add_argument("--games-per-strategy", type=int, default=12500)
    ap.add_argument("--out", default="run_all_5k.json")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    gps = 200 if args.quick else args.games_per_strategy
    jobs = [(s, gps, 0) for s in STRATEGIES]
    total_games = sum(g for _, g, _ in jobs)
    print("strategies=%d games_per_strategy=%d total_games=%d workers=%d"
          % (len(jobs), gps, total_games, args.workers), flush=True)

    t0 = time.time()
    results = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for k, summary in enumerate(ex.map(run_one, jobs)):
            results.append(summary)
            print("[%d/%d] %s survived=%d/%d elapsed=%.1fs" % (
                k + 1, len(jobs), summary["strategy"], summary["survived"],
                summary["games"], time.time() - t0), flush=True)

    reasonable = [s for s in results if s["strategy"] in sim.REASONABLE]
    tot_games = sum(s["games"] for s in reasonable)
    tot_surv = sum(s["survived"] for s in reasonable)
    surv_action_counts = {}
    for s in reasonable:
        for aid, n in s["survivor_action_counts"].items():
            surv_action_counts[aid] = surv_action_counts.get(aid, 0) + n
    out = {
        "games_per_strategy": gps,
        "total_games": total_games,
        "reasonable_games": tot_games,
        "reasonable_survived": tot_surv,
        "reasonable_survival_rate": round(tot_surv / tot_games, 4),
        "elapsed_s": round(time.time() - t0, 1),
        "strategies": results,
        "reasonable_aggregate": {
            "strategies": sim.REASONABLE, "games": tot_games,
            "survived": tot_surv,
            "survival_rate": round(tot_surv / tot_games, 4),
            "card_rates": {
                c: round(sum(s["card_rates"][c] * s["games"]
                             for s in reasonable) / tot_games, 4)
                for c in ("retreat", "tribal", "tora_bora")},
            "actions_in_survivors": sorted(set().union(
                *[set(s["actions_in_survivors"]) for s in reasonable])),
            "survivor_action_counts": dict(sorted(surv_action_counts.items())),
            "death_causes": {},
            "epilogue_grades": {},
        },
    }
    out["reasonable_aggregate"]["action_count_in_survivors"] = len(
        out["reasonable_aggregate"]["actions_in_survivors"])
    for s in reasonable:
        for cause, n in s["death_causes"].items():
            d = out["reasonable_aggregate"]["death_causes"]
            d[cause] = d.get(cause, 0) + n
        for g, n in s["epilogue_grades"].items():
            e = out["reasonable_aggregate"]["epilogue_grades"]
            e[g] = e.get(g, 0) + n
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print("wrote %s" % args.out)
    print(json.dumps(out["reasonable_aggregate"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the full Mexico balance sweep: 8 strategies x 9,375 games
(75,000 total), seed 0. Mirrors simulator/level4/run_all.py.

Seed convention matches sim.summarize / run_all_3k.json: every
strategy runs seeds seed..seed+games-1 (same seed0 for all
strategies). card_rates are over ALL games (sim.summarize
convention), matching the baseline run_all_3k.json.

Usage:
    python3 run_all.py [--games N] [--seed S] [--out PATH] [--strategies a b]
    python3 run_all.py --probe [--games N] [--seed S] [--out PATH]
        (probe mode: 500 games/strategy, same seeds, for staged
        change evaluation -- compare against the same-seed baseline)
"""

import argparse
import json
import statistics
import sys
from collections import Counter

import sim

STRATEGIES = ["balanced", "guerrilla_first", "capital_fortress",
              "trade_diplo", "people_first", "army_rush", "no_cards",
              "random"]
REASONABLE = STRATEGIES[:6]
CARDS = ("guerrilla", "europe_arms", "city_trap")
# Route groups for the mutually-exclusive T51 lines (see the task
# package warning 1): trap-route personas want the hidden card,
# fortress-route personas want capital >= 4.
TRAP_ROUTE = ["balanced", "guerrilla_first", "people_first"]
FORTRESS_ROUTE = ["capital_fortress", "trade_diplo", "army_rush"]


def run_strategy(strategy, games, seed):
    """Run one strategy; return the summary dict (same shape as
    sim.summarize, plus action_counts_in_survivors for A6)."""
    results = [sim.run_game(strategy, seed + i) for i in range(games)]
    survivors = [r for r in results if r["survived"]]
    deaths = [r for r in results if not r["survived"]]
    surv_actions = Counter()
    for r in survivors:
        surv_actions.update(r["actions"].keys())
    # Per-action USE counts in surviving games (A6: the new action
    # must be used > 0 times). run_game's "actions" dict already maps
    # action id -> times used in that game.
    use_counts = Counter()
    for r in survivors:
        for action, count in r["actions"].items():
            use_counts[action] += count
    totals = sorted(r["total"] for r in survivors)
    summary = {
        "strategy": strategy,
        "games": games,
        "survived": len(survivors),
        "survival_rate": round(len(survivors) / games, 4) if games else 0,
        "death_causes": dict(Counter(r["death_cause"] for r in deaths)),
        "median_death_turn": (statistics.median(
            [r["death_turn"] for r in deaths]) if deaths else None),
        "card_rates": {
            c: round(sum(1 for r in results if r["cards"][c]) / games, 4)
            for c in CARDS},
        "card_rates_survivors": {
            c: (round(sum(1 for r in survivors if r["cards"][c])
                      / len(survivors), 4) if survivors else None)
            for c in CARDS},
        "actions_in_survivors": sorted(surv_actions.keys()),
        "action_count_in_survivors": len(surv_actions),
        "action_use_counts_in_survivors": dict(use_counts),
        "survivor_total_mean": (round(statistics.mean(totals), 1)
                                if totals else None),
        "survivor_total_max": (max(totals) if totals else None),
        "survivor_final_mean": (
            {k: round(statistics.mean([r["final"][k] for r in survivors]), 1)
             for k in ("money", "people", "army", "diplo")}
            if survivors else None),
        "rescue_rate": round(
            sum(1 for r in results if r["rescue_used"]) / games, 4),
        "epilogue_grades": dict(Counter(
            r["epilogue"]["grade"] for r in survivors)),
    }
    if totals:
        summary["grade_distribution"] = dict(Counter(
            sim.grade(r["total"], r["final"]["money"], r["final"]["people"],
                      r["final"]["army"], r["final"]["diplo"])
            for r in survivors))
    return summary


def _route_group(summaries, group):
    """Aggregate survival + city_trap rate for one T51 route group."""
    members = [s for s in summaries if s["strategy"] in group]
    tot_games = sum(s["games"] for s in members)
    tot_surv = sum(s["survived"] for s in members)
    return {
        "strategies": group, "games": tot_games, "survived": tot_surv,
        "survival_rate": round(tot_surv / tot_games, 4) if tot_games else 0,
        "city_trap_rate": round(
            sum(s["card_rates"]["city_trap"] * s["games"]
                for s in members) / tot_games, 4) if tot_games else 0,
    }


def run_all(games_per_strategy=9375, seed=0, strategies=None):
    strategies = strategies or STRATEGIES
    summaries = []
    for name in strategies:
        # Same seed0 for every strategy, matching sim.summarize /
        # run_all_3k.json (each strategy runs seeds seed..seed+games-1).
        summaries.append(run_strategy(name, games_per_strategy, seed))
    reasonable = [s for s in summaries if s["strategy"] in REASONABLE]
    report = {"games_per_strategy": games_per_strategy, "seed": seed,
              "strategies": summaries}
    if reasonable:
        tot_games = sum(s["games"] for s in reasonable)
        tot_surv = sum(s["survived"] for s in reasonable)
        report["reasonable_aggregate"] = {
            "strategies": REASONABLE, "games": tot_games,
            "survived": tot_surv,
            "survival_rate": round(tot_surv / tot_games, 4),
            "card_rates": {
                c: round(sum(s["card_rates"][c] * s["games"]
                             for s in reasonable) / tot_games, 4)
                for c in CARDS},
            "actions_in_survivors": sorted(set().union(
                *[set(s["actions_in_survivors"]) for s in reasonable])),
            "trap_route": _route_group(summaries, TRAP_ROUTE),
            "fortress_route": _route_group(summaries, FORTRESS_ROUTE),
        }
        report["reasonable_aggregate"]["action_count_in_survivors"] = len(
            report["reasonable_aggregate"]["actions_in_survivors"])
    return report


def _cli(argv=None):
    parser = argparse.ArgumentParser(
        description="Mexico-level full balance sweep")
    parser.add_argument("--games", type=int, default=9375)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", default="run_all_5k.json")
    parser.add_argument("--strategies", nargs="+", default=None)
    parser.add_argument("--probe", action="store_true",
                        help="probe mode: 500 games/strategy")
    args = parser.parse_args(argv)
    games = 500 if args.probe else args.games
    out = args.out
    if args.probe and args.out == "run_all_5k.json":
        out = "run_all_probe.json"
    result = run_all(games_per_strategy=games, seed=args.seed,
                     strategies=args.strategies)
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    agg = result["reasonable_aggregate"]
    print("wrote %s" % out)
    print("reasonable: %d/%d = %.4f"
          % (agg["survived"], agg["games"], agg["survival_rate"]))
    for entry in result["strategies"]:
        print("  %-16s %6d/%6d = %.4f  cards %s"
              % (entry["strategy"], entry["survived"], entry["games"],
                 entry["survival_rate"],
                 {k: round(v, 3) for k, v in entry["card_rates"].items()}))
    print("  trap_route: %d/%d = %.4f trap=%.4f" % (
        agg["trap_route"]["survived"], agg["trap_route"]["games"],
        agg["trap_route"]["survival_rate"], agg["trap_route"]["city_trap_rate"]))
    print("  fortress_route: %d/%d = %.4f trap=%.4f" % (
        agg["fortress_route"]["survived"], agg["fortress_route"]["games"],
        agg["fortress_route"]["survival_rate"],
        agg["fortress_route"]["city_trap_rate"]))
    return 0


if __name__ == "__main__":
    sys.exit(_cli())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beam search for the Libya level of 《向美国复仇》.

Finds the optimal 102-turn route (beam search, width >= 5000). Reuses the
exact engine in sim.py; the deterministic transition here mirrors
sim.Game.play_turn step by step, in "zero" mode: every RNG draw returns
0.99, so raid_supply is never ambushed (but still collects +2 money when
the tripoli card is held), negotiations never collapse, no shock fires,
and the tripoli card's 70% join roll never triggers. The au card's
6-turn upkeep (-2 money, +2 army) is deterministic and is applied.

A self-check cross-validates transition() against sim.Game on random legal
routes (with a never-collapse RNG) and aborts on any mismatch.

Cards are branched in stage 0 (before the actions), in the engine's order
tripoli -> au -> sirte, each checked on the values left by the
previous card -- so tripoli + au, or tripoli + sirte, on the
same turn is legal, exactly as sim.run_game plays them. The T3 offer
branches in stage D (refuse/accept); accept dies at once, so the beam
only ever explores refuse.

The state carries 15 fields -- (money, people, army, diplo, front, tech,
mobilized_north, mobilized_south, refused, au_contacts, ambush_prep,
tripoli, au, sirte, rescue_used). au_contacts/ambush_prep are capped at
their card thresholds (2/3): only >= threshold matters, so capping loses
no optimal route (self_check compares the capped values). front and tech
are carried in full: front decides the T101 Sirte settlement and the
sirte card gate (<= 3); tech decides effective army (army + tech * 2),
which gates every battle floor and the T101 settlement.

beam_search() also reports the best no-shortfall final state (money >= 1,
the other three >= 20) and the T102 rating lines derived from it
(floor(85%) / floor(70%) of its total, the series method). Per Patch 1
the rating lines are recomputed from the post-change beam optimum
(floor, not round); the合入版 282/240/197 lines were the low-noise-search
口径 and are retained only as baseline history. sim.grade() keeps the
current lines (updated after the beam runs).

Standard library only. Run: python3 beam.py [--width N] [--mode zero]
[--objective total|money] [--out PATH] [--verbose] [--self-check]
"""

import argparse
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim

# state: (money, people, army, diplo, front, tech, mobilized_north,
# mobilized_south, refused, au_contacts, ambush_prep, tripoli, au,
# sirte, rescue_used)
INITIAL_STATE = (55, 45, 40, 15, 2, 0, False, False, False, 0, 0,
                 False, False, False, False)
CATEGORIES = ("internal", "military", "diplo")
CARD_ORDER = ("tripoli", "au", "sirte")


# --------------------------------------------------------------------------
# Card readiness on a state tuple (mirrors sim.Game.card_ready).
# --------------------------------------------------------------------------
def _card_ready(state, card, turn):
    (money, people, army, diplo, front, tech, mob_n, mob_s, refused,
     au_contacts, ambush_prep, tripoli, au, sirte, rescue_used) = state
    if card == "tripoli":
        return (not tripoli and mob_n and mob_s and people >= 50
                and refused)
    if card == "au":
        return (not au and tripoli and au_contacts >= 2
                and money >= 20 and people >= 50)
    if card == "sirte":
        return (not sirte and tripoli and ambush_prep >= 3
                and front <= 3 and turn <= 101)
    return False


def _play_card(state, card):
    """Apply one card's fx to a state tuple, clamping the four resources
    at 100 exactly as sim.Game.play_card does (clamp() caps above 100
    only; lower values are left alone until the end-of-turn failure
    check). Returns the new state tuple."""
    (money, people, army, diplo, front, tech, mob_n, mob_s, refused,
     au_contacts, ambush_prep, tripoli, au, sirte, rescue_used) = state
    if card == "tripoli":
        people, army = people + 8, army + 8
        tripoli = True
    elif card == "au":
        money, army, diplo = money - 18, army + 20, diplo + 2
        au = True
    elif card == "sirte":
        people, army = people + 5, army + 5
        sirte = True
    money = min(100, money)
    people = min(100, people)
    army = min(100, army)
    diplo = min(100, diplo)
    return (money, people, army, diplo, front, tech, mob_n, mob_s, refused,
            au_contacts, ambush_prep, tripoli, au, sirte, rescue_used)


def _stage0_cards(state, turn):
    """All legal card subsets for this turn, in engine order. Each entry
    is (new_state, (use_tripoli, use_au, use_sirte))."""
    results = []

    def rec(idx, cur, used):
        if idx == len(CARD_ORDER):
            results.append((cur, tuple(used)))
            return
        card = CARD_ORDER[idx]
        # Branch 1: do not play this card.
        rec(idx + 1, cur, used + [False])
        # Branch 2: play it, if ready on the values left so far.
        if _card_ready(cur, card, turn):
            rec(idx + 1, _play_card(cur, card), used + [True])

    rec(0, state, [])
    return results


# --------------------------------------------------------------------------
# Action legality / fx for a turn (mirrors sim.action_unlocked /
# sim.effective_fx; the state gates of the two new actions are read on
# the post-card, turn-start state, exactly as sim.play_turn snapshots
# it before validating the picks). Falls back to the base action table
# when run against the pre-change sim (no action_unlocked/effective_fx).
# --------------------------------------------------------------------------
def _legality(category, turn, army, diplo, tech):
    """Legal entries for a category: list of (id, fx_tuple)."""
    state = {"army": army, "diplo": diplo, "tech": tech}
    unlocked = getattr(sim, "action_unlocked", None)
    eff = getattr(sim, "effective_fx", None)
    entries = []
    for action in sim.ACTIONS[category]:
        if unlocked is not None and not unlocked(action["id"], turn, state):
            continue
        if eff is not None:
            fx = eff(action["id"], turn, tech)
        else:
            fx = action["fx"]
        entries.append((action["id"], fx))
    return entries


def _apply_action(state, category, action_id, fx):
    """Apply one action's fx + side effects (zero RNG mode)."""
    (money, people, army, diplo, front, tech, mob_n, mob_s, refused,
     au_contacts, ambush_prep, tripoli, au, sirte, rescue_used) = state
    money += fx[0]
    people += fx[1]
    army += fx[2]
    diplo += fx[3]
    if action_id == "fortify":
        front = min(5, front + 1)
    elif action_id == "mobilize_north":
        mob_n = True
    elif action_id == "mobilize_south":
        mob_s = True
    elif action_id == "ambush_prep":
        ambush_prep = min(3, ambush_prep + 1)
    elif action_id == "upgrade":
        if tech < 3:
            tech += 1
    elif action_id == "au_contact":
        au_contacts = min(2, au_contacts + 1)
    elif action_id == "raid_supply":
        # Zero mode: no ambush (draw 0.99); tripoli card still pays +2.
        if tripoli:
            money += 2
    # negotiate: zero mode, never collapses.
    return (money, people, army, diplo, front, tech, mob_n, mob_s, refused,
            au_contacts, ambush_prep, tripoli, au, sirte, rescue_used)


# --------------------------------------------------------------------------
# End of turn: card periodic effects, upkeep, event, failure + rescue,
# clamp. Mirrors sim.Game.play_turn steps after the actions.
# Returns the end-of-turn state tuple, or None if the turn ends in failure.
# --------------------------------------------------------------------------
def _battle(state, need_good, need_ok, good_fx, ok_fx, bad_fx, floor):
    """Battle event by effective-army tiers (army + tech * 2).
    Returns (new_state, outcome) where outcome is 'good'/'ok'/'bad',
    or (state, 'overrun') if the floor fails (death, no rescue)."""
    (money, people, army, diplo, front, tech, mob_n, mob_s, refused,
     au_contacts, ambush_prep, tripoli, au, sirte, rescue_used) = state
    eff = army + tech * 2
    if floor is not None and eff < floor:
        return state, "overrun"
    if eff >= need_good:
        fx = good_fx
    elif eff >= need_ok:
        fx = list(ok_fx)
        if tripoli or au:
            fx[2] += 2
        fx = tuple(fx)
    else:
        fx = bad_fx
    return (money + fx[0], people + fx[1], army + fx[2], diplo + fx[3],
            front, tech, mob_n, mob_s, refused, au_contacts, ambush_prep,
            tripoli, au, sirte, rescue_used), ("good" if eff >= need_good
                                               else "ok" if eff >= need_ok
                                               else "bad")


def _finish_turn(state, turn, refuse=True):
    (money, people, army, diplo, front, tech, mob_n, mob_s, refused,
     au_contacts, ambush_prep, tripoli, au, sirte, rescue_used) = state
    # Card periodic effects (zero mode: tripoli join roll never fires).
    if au and turn % 6 == 0:
        money -= 2
        army += 2
    # War upkeep.
    up = sim.upkeep(turn)
    money += up[0]
    people += up[1]
    army += up[2]
    diplo += up[3]
    # Shock: zero mode, none fires (draw 0.99).
    # Historical event.
    state = (money, people, army, diplo, front, tech, mob_n, mob_s, refused,
             au_contacts, ambush_prep, tripoli, au, sirte, rescue_used)
    dead = False
    if turn == 3:
        if refuse:
            state = (money, people + 3, army, diplo - 2, front, tech,
                     mob_n, mob_s, True, au_contacts, ambush_prep, tripoli,
                     au, sirte, rescue_used)
        else:
            return None  # accepted the offer: immediate loss
    elif turn == 20:
        if diplo >= 25:
            state = (money, people + 3, army, diplo + 4, front, tech,
                     mob_n, mob_s, refused, au_contacts, ambush_prep,
                     tripoli, au, sirte, rescue_used)
        else:
            state = (money, people - 2, army, diplo - 2, front, tech,
                     mob_n, mob_s, refused, au_contacts, ambush_prep,
                     tripoli, au, sirte, rescue_used)
    elif turn == 40:
        state = (money - 6, people - 2, army, diplo - 2, front, tech,
                 mob_n, mob_s, refused, au_contacts, ambush_prep, tripoli,
                 au, sirte, rescue_used)
    elif turn == 60:
        state = (money - 4, people - 3, army, diplo, front, tech,
                 mob_n, mob_s, refused, au_contacts, ambush_prep, tripoli,
                 au, sirte, rescue_used)
    elif turn == 70:
        state = (money, people - 5, army, diplo - 2, front, tech,
                 mob_n, mob_s, refused, au_contacts, ambush_prep, tripoli,
                 au, sirte, rescue_used)
    elif turn == 77:
        state, outcome = _battle(state, 46, 36, (0, 3, -4, 0),
                                 (0, -3, -7, 0), (0, -7, -10, 0), floor=None)
        if outcome == "overrun":
            return None
    elif turn == 80:
        state, outcome = _battle(state, 50, 38, (0, 3, -4, 0),
                                 (0, -3, -7, 0), (0, -7, -10, 0), floor=22)
        if outcome == "overrun":
            return None
    elif turn == 85:
        if au:
            state = (money, people + 4, army - 2, diplo + 6, front, tech,
                     mob_n, mob_s, refused, au_contacts, ambush_prep,
                     tripoli, au, sirte, rescue_used)
        else:
            state, outcome = _battle(state, 50, 38, (0, 3, -4, 0),
                                     (0, -3, -7, 0), (0, -6, -10, 0),
                                     floor=24)
            if outcome == "overrun":
                return None
    elif turn == 95:
        state, outcome = _battle(state, 52, 40, (0, 4, -4, 0),
                                 (0, -2, -7, 0), (0, -6, -10, 0), floor=26)
        if outcome == "overrun":
            return None
    elif turn == 101:
        if sirte:
            eff = army + tech * 2
            if eff < 20:
                return None  # trap failed: captured
            state = (money + 6, people + 8, army - 6, diplo + 6, front,
                     tech, mob_n, mob_s, refused, au_contacts, ambush_prep,
                     tripoli, au, sirte, rescue_used)
        else:
            eff = army + tech * 2
            score = eff + front * 8
            if front >= 4 and eff >= 60:
                state = (money, people + 5, army - 6, diplo, front, tech,
                         mob_n, mob_s, refused, au_contacts, ambush_prep,
                         tripoli, au, sirte, rescue_used)
            elif score >= 100:
                state = (money, people + 3, army - 9, diplo,
                         max(0, front - 1), tech, mob_n, mob_s, refused,
                         au_contacts, ambush_prep, tripoli, au, sirte,
                         rescue_used)
            else:
                state = (money, people - 8, army - 11, diplo,
                         max(0, front - 1), tech, mob_n, mob_s, refused,
                         au_contacts, ambush_prep, tripoli, au, sirte,
                         rescue_used)
    (money, people, army, diplo, front, tech, mob_n, mob_s, refused,
     au_contacts, ambush_prep, tripoli, au, sirte, rescue_used) = state
    # Failure check on raw, unclamped values, with the once-per-game
    # rescue intercepting a money/people collapse (never on T102).
    if money < 0 or people <= 0 or army < 0 or diplo < 0:
        if (money < 0 or people <= 0) and army >= 0 and diplo >= 0 \
                and not rescue_used and turn < sim.NUM_TURNS:
            if money < 0 and people <= 0:
                money, people = 0, 1
            elif money < 0:
                money, people = 0, max(1, people - 2)
            else:
                people, money = 1, max(0, money - 2)
            rescue_used = True
        else:
            return None
    # Clamp (upper only, as in sim; front capped at 5, tech at 3).
    money = max(0, min(100, money))
    people = max(0, min(100, people))
    army = max(0, min(100, army))
    diplo = max(0, min(100, diplo))
    front = max(0, min(5, front))
    tech = max(0, min(3, tech))
    return (money, people, army, diplo, front, tech, mob_n, mob_s, refused,
            au_contacts, ambush_prep, tripoli, au, sirte, rescue_used)


def transition(state, turn, choice, mode="zero"):
    """Apply one turn deterministically. choice: {"internal": id,
    "military": id, "diplo": id, "tripoli": bool, "au": bool,
    "sirte": bool, "refuse": bool}. Returns the end-of-turn state tuple,
    or None if the turn ends in failure. mode must be "zero"."""
    if mode != "zero":
        raise ValueError("level 14 beam only supports mode 'zero'")
    # 0. cards, in engine order.
    cur = state
    for card in CARD_ORDER:
        if choice.get(card):
            if not _card_ready(cur, card, turn):
                raise ValueError("%s not ready on turn %d" % (card, turn))
            cur = _play_card(cur, card)
    # 1. three actions, internal -> military -> diplo. Legality is read
    # once on the post-card, turn-start state (as sim.play_turn does).
    leg = {cat: dict(_legality(cat, turn, cur[2], cur[3], cur[5]))
           for cat in CATEGORIES}
    for category in CATEGORIES:
        action_id = choice[category]
        entries = leg[category]
        if action_id not in entries:
            raise ValueError("unknown/locked %s action %r on turn %d"
                             % (category, action_id, turn))
        cur = _apply_action(cur, category, action_id, entries[action_id])
    # 2-6. periodic effects, upkeep, event, failure + rescue, clamp.
    return _finish_turn(cur, turn, refuse=choice.get("refuse", True))


# --------------------------------------------------------------------------
# Self-check: transition() vs sim.Game on random legal routes.
# --------------------------------------------------------------------------
class _NeverCollapseRng:
    def random(self):
        return 0.99


def _capped_game_state(game):
    return (game.money, game.people, game.army, game.diplo, game.front,
            game.tech, game.mobilized_north, game.mobilized_south,
            game.refused_peace, min(2, game.au_contacts),
            min(3, game.ambush_prep), game.cards["tripoli"],
            game.cards["au"], game.cards["sirte"], game.rescue_used)


def self_check(trials=200, seed=12345):
    """Cross-validate transition() against the engine. Raises on mismatch.

    Random legal routes: cards played when ready with p=0.5 (engine
    order), actions picked uniformly among the unlocked ones, T3 always
    refused. The compared state is the full 15-field tuple with the
    card counters capped at their thresholds.
    """
    rng = random.Random(seed)
    available = getattr(sim, "available_actions", None)
    for trial in range(trials):
        game = sim.Game(rng=_NeverCollapseRng())
        state = INITIAL_STATE
        for turn in range(1, sim.NUM_TURNS + 1):
            choice = {}
            for card in CARD_ORDER:
                if game.card_ready(card) and rng.random() < 0.5:
                    game.play_card(card)
                    choice[card] = True
            if available is not None:
                avail = available(game.turn, game.state())
            else:
                avail = {cat: [a["id"] for a in acts]
                         for cat, acts in sim.ACTIONS.items()}
            for cat in CATEGORIES:
                choice[cat] = rng.choice(avail[cat])
            choice["refuse"] = True
            game.play_turn({cat: choice[cat] for cat in CATEGORIES},
                           choice_refuse=True)
            nxt = transition(state, turn, choice, "zero")
            if not game.alive:
                if nxt is not None:
                    raise AssertionError(
                        "trial %d turn %d: engine failed (%s) but transition "
                        "survived: %r" % (trial, turn, game.death_cause, nxt))
                break
            got = _capped_game_state(game)
            if nxt != got:
                raise AssertionError(
                    "trial %d turn %d choice %r: engine %r != transition %r"
                    % (trial, turn, choice, got, nxt))
            state = nxt
            if game.turn > sim.NUM_TURNS:
                break
    return True


# --------------------------------------------------------------------------
# Scoring helpers.
# --------------------------------------------------------------------------
def _score_total(state):
    return state[0] + state[1] + state[2] + state[3]


def _collapse_max_money(d):
    """Collapse entries that agree on everything except money, keeping max
    money. Money is weakly dominant: for fixed everything else a
    higher-money state can do everything a lower-money one can and ends
    with a total at least as high."""
    best = {}
    for key, value in d.items():
        group = key[1:]
        if group not in best or key[0] > best[group][0][0]:
            best[group] = (key, value)
    return {key: value for key, value in best.values()}


def _prune(beam, width, objective):
    """Keep top `width` by objective score, reserving 20% of the beam for
    the highest-money states (pure total-score pruning fills the beam
    with states that burned all their money and die of bankruptcy)."""
    beam = _collapse_max_money(beam)
    if len(beam) <= width:
        return beam
    items = list(beam.items())
    n_reserve = max(1, width // 5)
    if objective == "money":
        main = sorted(items, key=lambda kv: (-kv[0][0], -_score_total(kv[0]), kv[0]))
        reserve = sorted(items, key=lambda kv: (-_score_total(kv[0]), -kv[0][0], kv[0]))
    else:
        main = sorted(items, key=lambda kv: (-_score_total(kv[0]), -kv[0][0], kv[0]))
        reserve = sorted(items, key=lambda kv: (-kv[0][0], -_score_total(kv[0]), kv[0]))
    keep = {}
    for kv in main[:width - n_reserve]:
        keep[kv[0]] = kv[1]
    for kv in reserve[:n_reserve]:
        keep[kv[0]] = kv[1]
    return keep


def _prune_working(working, cap, objective):
    """Mid-turn prune with the same money-diversity reserve as _prune."""
    working = _collapse_max_money(working)
    if len(working) <= cap:
        return working
    items = list(working.items())
    n_reserve = max(1, cap // 5)
    if objective == "money":
        main = sorted(items, key=lambda kv: (-kv[0][0], -_score_total(kv[0][:4]), kv[0]))
        reserve = sorted(items, key=lambda kv: (-_score_total(kv[0][:4]), -kv[0][0], kv[0]))
    else:
        main = sorted(items, key=lambda kv: (-_score_total(kv[0][:4]), -kv[0][0], kv[0]))
        reserve = sorted(items, key=lambda kv: (-kv[0][0], -_score_total(kv[0][:4]), kv[0]))
    keep = {}
    for kv in main[:cap - n_reserve]:
        keep[kv[0]] = kv[1]
    for kv in reserve[:n_reserve]:
        keep[kv[0]] = kv[1]
    return keep


def _epilogue(army, diplo):
    """T103-T106 counter-attack on Benghazi outcome for a final state
    (mirrors sim.Game.epilogue with choice 'capture')."""
    if army >= 75:
        scale = 3
    elif army >= 55:
        scale = 2
    elif army >= 35:
        scale = 1
    else:
        return ("空手而归", 0)
    if diplo >= 52:
        kept = scale
    elif diplo >= 36:
        kept = max(1, scale - 1)
    else:
        return ("到手又丢了", 0)
    score = kept * 5
    grade = {3: "大仇得报", 2: "反击主力", 1: "留了个念想"}[kept]
    return (grade, score)


# --------------------------------------------------------------------------
# Beam search.
# --------------------------------------------------------------------------
def beam_search(width=5000, mode="zero", objective="total", verbose=False):
    """Beam search over 102 turns. Returns a report dict.

    Stage 0 branches the cards; stages A-C pick one action per category
    (legality fixed on the post-card turn-start state); stage D applies
    the periodic effects, upkeep, event, failure check (+ rescue) and
    clamp. If the beam empties before T102, best_total is None and the
    report records how far the beam got.
    """
    if mode != "zero":
        raise ValueError("level 14 beam only supports mode 'zero'")
    beam = {INITIAL_STATE: None}
    parents = []  # per turn: {end_state: (parent_state, choice)}
    survivors = []
    stage_cap = max(width * 4, 1000)
    for turn in range(1, sim.NUM_TURNS + 1):
        # Stage 0: card branches.
        working = {}
        for state in beam:
            for post, used in _stage0_cards(state, turn):
                key = post
                if key not in working:
                    working[key] = (state, (used[0], used[1], used[2],
                                            None, None, None))
        # Stages A-C: one category each.
        for ci, category in enumerate(CATEGORIES):
            leg_cache = {}
            nxt = {}
            for key, (parent, partial) in working.items():
                cache_key = (key[2], key[3], key[5])  # army, diplo, tech
                if cache_key not in leg_cache:
                    leg_cache[cache_key] = _legality(
                        category, turn, key[2], key[3], key[5])
                for action_id, fx in leg_cache[cache_key]:
                    new_partial = list(partial)
                    new_partial[ci + 3] = action_id
                    new_key = _apply_action(key, category, action_id, fx)
                    if new_key not in nxt:
                        nxt[new_key] = (parent, tuple(new_partial))
            working = _prune_working(nxt, stage_cap, objective)
        # Stage D: periodic effects, upkeep, event, failure, clamp.
        new_beam = {}
        turn_parents = {}
        for key, (parent, partial) in working.items():
            end_state = _finish_turn(key, turn, refuse=True)
            if end_state is None:
                continue
            if end_state not in new_beam:
                choice = {"tripoli": partial[0], "au": partial[1],
                          "sirte": partial[2], "internal": partial[3],
                          "military": partial[4], "diplo": partial[5],
                          "refuse": True}
                new_beam[end_state] = None
                turn_parents[end_state] = (parent, choice)
        beam = _prune(new_beam, width, objective)
        parents.append({s: turn_parents[s] for s in beam})
        survivors.append(len(beam))
        if verbose:
            print("turn %d: beam %d" % (turn, len(beam)), file=sys.stderr)
        if not beam:
            break
    if not beam:
        return {"mode": mode, "objective": objective, "width": width,
                "best_total": None, "best_money": None, "best_state": None,
                "best_grade": None, "route": [], "survivors_per_turn": survivors,
                "final_beam_size": 0, "last_turn_reached": len(survivors),
                "epilogue": None, "best_no_shortfall_total": None,
                "best_no_shortfall_state": None, "t102_rating_lines": None}
    if objective == "money":
        best_state = max(beam, key=lambda s: (s[0], _score_total(s), s[1], s[5]))
    else:
        best_state = max(beam, key=lambda s: (_score_total(s), s[0], s[1], s[5]))
    route = _reconstruct(parents, best_state, mode)
    # Consistency check: the replayed route must land exactly on best_state.
    if route:
        last = route[-1]
        replayed = (last["end_money"], last["end_people"], last["end_army"],
                    last["end_diplo"], last["end_front"], last["end_tech"],
                    last["end_mob_north"], last["end_mob_south"],
                    last["end_refused"], last["end_au_contacts"],
                    last["end_ambush_prep"], last["tripoli"], last["au"],
                    last["sirte"], last["rescue_used"])
        if tuple(replayed) != tuple(best_state):
            raise AssertionError(
                "beam route replay %r != best_state %r" % (replayed, best_state))
    grade = sim.grade(_score_total(best_state), best_state[0],
                      best_state[1], best_state[2], best_state[3])
    no_shortfall = [s for s in beam
                    if s[0] >= 1 and s[1] >= 20 and s[2] >= 20 and s[3] >= 20]
    if no_shortfall:
        best_ns = max(no_shortfall,
                      key=lambda s: (_score_total(s), s[0], s[1], s[5]))
        ns_total = _score_total(best_ns)
        t102_lines = {"base_total": ns_total,
                      "solid": math.floor(0.85 * ns_total),
                      "steady": math.floor(0.70 * ns_total)}
    else:
        best_ns = None
        ns_total = None
        t102_lines = None
    epilogue = _epilogue(best_state[2], best_state[3])
    return {"mode": mode, "objective": objective, "width": width,
            "best_total": _score_total(best_state),
            "best_money": best_state[0],
            "best_state": list(best_state), "best_grade": grade,
            "route": route, "survivors_per_turn": survivors,
            "final_beam_size": len(beam),
            "last_turn_reached": len(survivors), "epilogue": epilogue,
            "best_no_shortfall_total": ns_total,
            "best_no_shortfall_state": (list(best_ns) if best_ns else None),
            "t102_rating_lines": t102_lines}


def _reconstruct(parents, best_state, mode="zero"):
    """Walk backpointers and replay the route to get per-turn end states."""
    choices = []
    state = best_state
    for turn in range(len(parents), 0, -1):
        parent, choice = parents[turn - 1][state]
        choices.append(choice)
        state = parent
    choices.reverse()
    route = []
    state = INITIAL_STATE
    for i, choice in enumerate(choices):
        turn = i + 1
        state = transition(state, turn, choice, mode)
        route.append({"turn": turn,
                      "choice_tripoli": choice.get("tripoli", False),
                      "choice_au": choice.get("au", False),
                      "choice_sirte": choice.get("sirte", False),
                      "internal": choice["internal"],
                      "military": choice["military"],
                      "diplo": choice["diplo"],
                      "end_money": state[0], "end_people": state[1],
                      "end_army": state[2], "end_diplo": state[3],
                      "end_front": state[4], "end_tech": state[5],
                      "end_mob_north": state[6], "end_mob_south": state[7],
                      "end_refused": state[8], "end_au_contacts": state[9],
                      "end_ambush_prep": state[10],
                      "tripoli": state[11], "au": state[12],
                      "sirte": state[13], "rescue_used": state[14]})
    return route


def _cli(argv=None):
    parser = argparse.ArgumentParser(
        description="Libya beam search for 《向美国复仇》"
    )
    parser.add_argument("--width", type=int, default=5000)
    parser.add_argument("--mode", choices=["zero"], default="zero")
    parser.add_argument("--objective", choices=["total", "money"], default="total")
    parser.add_argument("--out", default=None)
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    if args.self_check:
        print("self_check...", flush=True)
        ok = self_check()
        print("self_check passed:", ok)
        return 0
    report = beam_search(width=args.width, mode=args.mode,
                         objective=args.objective, verbose=args.verbose)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        print("wrote %s" % args.out)
    summary = {k: report[k] for k in
               ("mode", "objective", "width", "best_total",
                "best_money", "best_state", "best_grade", "epilogue",
                "best_no_shortfall_total", "best_no_shortfall_state",
                "t102_rating_lines", "final_beam_size", "last_turn_reached")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(_cli())

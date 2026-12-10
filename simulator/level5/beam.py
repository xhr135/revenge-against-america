"""Beam search for the Mexico level of 《向美国复仇》.

Finds the optimal 65-turn route (beam search, width >= 5000). Reuses the
exact engine in sim.py; the deterministic transition here mirrors
sim.Game.play_turn step by step, with randomness resolved in "zero"
mode: every rng draw returns 0.99, i.e. raid is never ambushed,
negotiation never collapses, no shock fires, and the guerrilla
扩编 (70% on turn % 4 == 0) never triggers -- the same convention as
level 2's _NeverCollapseRng. Mode "expected" is not supported: level 5
has no probe-like action with an expected-value replacement.

Cards are branched in stage 0 (before the actions), in sim.run_game
order (guerrilla -> europe_arms -> city_trap); each card may be taken
or skipped when legal on turn-start state, so guerrilla + europe_arms
on the same turn is legal when the europe prerequisites hold after the
guerrilla effects -- exactly as sim.play_card's sequential loop allows.
The T3 cession offer is always refused in the beam (accept = immediate
loss).

The state carries 14 fields -- (money, people, army, diplo, capital,
mobilized_north, mobilized_central, refused_cession, europe_contacts,
trap_prep, guerrilla, europe_arms, city_trap, rescue_used).
europe_contacts / trap_prep are capped at 2 / 3: beyond those values no
check in the engine can tell the difference (europe_arms needs
contacts >= 2, city_trap needs trap_prep >= 3). capital_fallen is not
carried: it is only ever set on a death path, so no surviving state
has it.

beam_search() also reports the best no-shortfall final state (money >= 1,
the other three >= 20) and the T65 rating lines derived from it
(floor(85%) / floor(70%) of its total, per Patch 1 A3); sim.grade()
uses these same lines.

Standard library only. Run: python3 beam.py [--width N] [--mode zero]
[--objective total|money] [--out PATH] [--verbose]
"""

import argparse
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim

# state: (money, people, army, diplo, capital, mobilized_north,
# mobilized_central, refused_cession, europe_contacts, trap_prep,
# guerrilla, europe_arms, city_trap, rescue_used)
INITIAL_STATE = (30, 60, 40, 25, 2, False, False, False, 0, 0,
                 False, False, False, False)
CATEGORIES = ("internal", "military", "diplo")
CARDS = ("guerrilla", "europe_arms", "city_trap")


def _fx(action_id, turn):
    """Effective fx as a 4-tuple, mirroring sim.effective_fx when it
    exists (turn-varying windows); falls back to the base table on the
    pre-change simulator, with the inline silver_trade rule replicated
    (Veracruz blockade halves silver income from T32: +6 -> +3)."""
    if hasattr(sim, "effective_fx"):
        return tuple(sim.effective_fx(action_id, turn))
    fx = list(sim.ACTION_BY_ID[action_id]["fx"])
    if action_id == "silver_trade" and turn >= 32:
        fx[0] = 3
    return tuple(fx)


def _unlocked(action_id, turn):
    """Turn-gated actions; falls back to always-unlocked on the
    pre-change simulator (no action_unlocked yet)."""
    if hasattr(sim, "action_unlocked"):
        return sim.action_unlocked(action_id, turn)
    return True


def _build_action_tables():
    tables = {}
    for turn in range(1, sim.NUM_TURNS + 1):
        per_cat = {}
        for cat in CATEGORIES:
            entries = []
            for action in sim.ACTIONS[cat]:
                if not _unlocked(action["id"], turn):
                    continue
                entries.append((action["id"], _fx(action["id"], turn)))
            per_cat[cat] = entries
        tables[turn] = per_cat
    return tables


ACTION_TABLES = _build_action_tables()


def _card_ready(state, turn, card, m, p, capital, guerrilla):
    """Mirror sim.Game.card_ready on turn-start values, with the
    money/people values as updated by earlier stage-0 card plays
    this turn."""
    if card == "guerrilla":
        return (not guerrilla) and state[5] and state[6] \
            and p >= 50 and state[7]
    if card == "europe_arms":
        return guerrilla and state[8] >= 2 and m >= 20 and p >= 50
    if card == "city_trap":
        return guerrilla and state[9] >= 3 and capital <= 3 \
            and turn <= 51
    return False


def _card_options(state, turn):
    """All stage-0 card combinations, in sim.run_game order
    (guerrilla -> europe_arms -> city_trap), each card taken or skipped
    when legal. Returns a list of (guerrilla, europe_arms, city_trap,
    money, people, army, diplo) after the plays."""
    (money, people, army, diplo, capital) = state[0], state[1], \
        state[2], state[3], state[4]
    guerrilla, europe_arms, city_trap = state[10], state[11], state[12]

    def expand(idx, m, p, a, d, gu, eu, ct):
        if idx == 3:
            return [(gu, eu, ct, m, p, a, d)]
        card = CARDS[idx]
        out = []
        # skip
        out += expand(idx + 1, m, p, a, d, gu, eu, ct)
        # take, if legal on the values as updated so far. The
        # not-held check is load-bearing: without it the forward pass
        # would offer a phantom second play of an already-held card
        # (verified: turn 6 replayed -18 money / +25 army / +3 diplo
        # for an already-held europe_arms).
        ready = False
        if card == "guerrilla":
            ready = (not gu) and state[5] and state[6] \
                and p >= 50 and state[7]
        elif card == "europe_arms":
            ready = (not eu) and gu and state[8] >= 2 \
                and m >= 20 and p >= 50
        elif card == "city_trap":
            ready = (not ct) and gu and state[9] >= 3 \
                and capital <= 3 and turn <= 51
        if ready:
            m2, p2, a2, d2 = m, p, a, d
            if card == "guerrilla":
                p2 = min(100, p2 + 8)
                a2 = min(100, a2 + 10)
                gu2, eu2, ct2 = True, eu, ct
            elif card == "europe_arms":
                m2, a2, d2 = m2 - 18, min(100, a2 + 25), min(100, d2 + 3)
                gu2, eu2, ct2 = gu, True, ct
            else:
                p2 = min(100, p2 + 5)
                a2 = min(100, a2 + 5)
                gu2, eu2, ct2 = gu, eu, True
            out += expand(idx + 1, m2, p2, a2, d2, gu2, eu2, ct2)
        return out

    return expand(0, money, people, army, diplo,
                  guerrilla, europe_arms, city_trap)


# --------------------------------------------------------------------------
# Deterministic transition (mirrors sim.Game.play_turn exactly, zero mode).
# --------------------------------------------------------------------------
def transition(state, turn, choice, probe_mode="zero"):
    """Apply one turn deterministically.

    state: the 14-field tuple at turn start (clamped values). choice:
    {"internal": id, "military": id, "diplo": id, "guerrilla": bool,
    "europe_arms": bool, "city_trap": bool} (card choices default to
    decline). Returns the end-of-turn state tuple, or None if the turn
    ends in failure. probe_mode "zero" only: every rng draw returns
    0.99 (no ambush, no collapse, no shock, no guerrilla扩编).
    """
    if probe_mode != "zero":
        raise ValueError("level 5 beam only supports zero mode")
    (money, people, army, diplo, capital, mobilized_north,
     mobilized_central, refused_cession, europe_contacts, trap_prep,
     guerrilla, europe_arms, city_trap, rescue_used) = state

    # 0. card plays (stage 0, sim.run_game order). The choice flags
    # record the HOLDING after stage 0 (as the beam stores them), so
    # a flag that is already held is a no-op -- only play when the
    # card is not yet held.
    use_gu = bool(choice.get("guerrilla"))
    use_eu = bool(choice.get("europe_arms"))
    use_ct = bool(choice.get("city_trap"))
    if use_gu and not guerrilla:
        if not _card_ready(state, turn, "guerrilla", money, people,
                           capital, guerrilla):
            raise ValueError("guerrilla not allowed on turn %d" % turn)
        people = min(100, people + 8)
        army = min(100, army + 10)
        guerrilla = True
    if use_eu and not europe_arms:
        if not _card_ready(state, turn, "europe_arms", money, people,
                           capital, guerrilla):
            raise ValueError("europe_arms not allowed on turn %d" % turn)
        money -= 18
        army = min(100, army + 25)
        diplo = min(100, diplo + 3)
        europe_arms = True
    if use_ct and not city_trap:
        if not _card_ready(state, turn, "city_trap", money, people,
                           capital, guerrilla):
            raise ValueError("city_trap not allowed on turn %d" % turn)
        people = min(100, people + 5)
        army = min(100, army + 5)
        city_trap = True

    # 1. three actions, internal -> military -> diplo.
    for category in CATEGORIES:
        action_id = choice[category]
        entry = None
        for cand in ACTION_TABLES[turn][category]:
            if cand[0] == action_id:
                entry = cand
                break
        if entry is None:
            raise ValueError("unknown %s action %r on turn %d"
                             % (category, action_id, turn))
        dm, dp, da, dd = entry[1]
        money += dm
        people += dp
        army += da
        diplo += dd
        if action_id == "mobilize_north":
            mobilized_north = True
        elif action_id == "mobilize_central":
            mobilized_central = True
        elif action_id == "fortify_capital":
            capital = min(5, capital + 1)
        elif action_id == "trap_prep":
            trap_prep = min(3, trap_prep + 1)
        elif action_id == "europe":
            europe_contacts = min(2, europe_contacts + 1)
        elif action_id == "raid_supply":
            if guerrilla:
                money += 2  # zero mode: never ambushed; guerrilla loot

    # 2. card periodic effects (zero mode: guerrilla扩编 never triggers).
    if europe_arms and turn % 6 == 0:
        money -= 1
        army += 2

    # 3. upkeep.
    u = sim.upkeep(turn)
    money += u[0]
    people += u[1]
    army += u[2]
    diplo += u[3]

    # 4. shocks: zero mode -> none.

    # 5. event (T3 always refused: accept = immediate loss) + failure
    # check + clamp, via the event-only helper.
    mid = (money, people, army, diplo, capital, mobilized_north,
           mobilized_central, refused_cession, europe_contacts,
           trap_prep, guerrilla, europe_arms, city_trap, rescue_used)
    return _event_only(mid, turn)


def _battle(army, need_good, need_ok, good_fx, ok_fx, bad_fx,
            guerrilla, capital_floor=None):
    """Battle event: three tiers by army, with the guerrilla +2 army
    bonus on the ok tier. Returns (money, people, army, diplo) deltas
    plus a death flag (army below the capital floor = capital falls)."""
    if capital_floor is not None and army < capital_floor:
        return None
    if army >= need_good:
        return good_fx
    if army >= need_ok:
        fx = list(ok_fx)
        if guerrilla:
            fx[2] += 2
        return tuple(fx)
    return bad_fx


def _event_only(state, turn):
    """Event + failure check + clamp for a mid-turn state (after
    actions, card periodic and upkeep). Mirrors sim.Game.event +
    check_fail + clamp, zero mode (T3 always refused). Returns the
    end-of-turn state tuple, or None if the turn ends in failure."""
    (money, people, army, diplo, capital, mobilized_north,
     mobilized_central, refused_cession, europe_contacts, trap_prep,
     guerrilla, europe_arms, city_trap, rescue_used) = state
    if turn == 1:
        people += 2
        diplo += -3
    elif turn == 2:
        fx = _battle(army, 48, 38, (0, 4, -2, 0), (0, -2, -5, 0),
                     (0, -6, -8, 0), guerrilla)
        money, people, army, diplo = (money + fx[0], people + fx[1],
                                      army + fx[2], diplo + fx[3])
    elif turn == 3:
        refused_cession = True
        people += 3
        diplo += -2
    elif turn == 8:
        money += -4
        people += -2
    elif turn == 15:
        fx = _battle(army, 54, 42, (0, 4, -3, 0), (0, -2, -6, 0),
                     (0, -6, -9, 0), guerrilla)
        money, people, army, diplo = (money + fx[0], people + fx[1],
                                      army + fx[2], diplo + fx[3])
    elif turn == 21:
        people += -3
        army += 2
        diplo += -2
    elif turn == 26:
        money += -4
        people += -3
    elif turn == 31:
        fx = _battle(army, 58, 44, (0, 5, -4, 0), (0, -2, -7, 0),
                     (0, -7, -10, 0), guerrilla, capital_floor=22)
        if fx is None:
            return None  # capital falls
        money, people, army, diplo = (money + fx[0], people + fx[1],
                                      army + fx[2], diplo + fx[3])
    elif turn == 32:
        people += -3
        diplo += -2
    elif turn == 36:
        fx = _battle(army, 60, 46, (0, 4, -4, 0), (0, -3, -7, 0),
                     (0, -7, -10, 0), guerrilla, capital_floor=24)
        if fx is None:
            return None  # capital falls
        money, people, army, diplo = (money + fx[0], people + fx[1],
                                      army + fx[2], diplo + fx[3])
    elif turn == 42:
        if diplo >= 45:
            money += 3
            people += 2
            diplo += 2
        else:
            people += -2
            diplo += -3
    elif turn == 49:
        fx = _battle(army, 64, 50, (0, 4, -5, 0), (0, -3, -8, 0),
                     (0, -7, -11, 0), guerrilla, capital_floor=26)
        if fx is None:
            return None  # capital falls
        money, people, army, diplo = (money + fx[0], people + fx[1],
                                      army + fx[2], diplo + fx[3])
    elif turn == 51:
        if city_trap:
            if army < 20:
                return None  # capital falls
            money += 6
            people += 8
            army += -4
            diplo += 5
        elif capital >= 4 and army >= 55:
            people += 5
            army += -5
        elif army + capital * 8 >= 95:
            people += 3
            army += -8
            capital = max(0, capital - 1)
        else:
            return None  # capital falls
    elif turn == 56:
        if guerrilla:
            money += 2
            people += 3
        else:
            money += -3
            people += -4
            army += -3
    elif turn == 60:
        if diplo >= 50:
            money += 4
            diplo += 3
        else:
            money += -3
    elif turn == 63:
        fx = _battle(army, 56, 44, (0, 3, -3, 0), (0, -3, -6, 0),
                     (0, -6, -9, 0), guerrilla, capital_floor=28)
        if fx is None:
            return None  # capital falls
        money, people, army, diplo = (money + fx[0], people + fx[1],
                                      army + fx[2], diplo + fx[3])
    # Failure check, in sim.check_fail order, with the once-per-game
    # rescue intercepting a money/people collapse. Unlike level 4,
    # level 5's rescue fires even when army/diplo are already below
    # zero (it then still dies on the army/diplo check) -- mirrored
    # exactly: rescue first, then the army/diplo check.
    money_dead = money < 0
    people_dead = people <= 0
    if (money_dead or people_dead) and not rescue_used \
            and turn < sim.NUM_TURNS:
        rescue_used = True
        if money_dead and people_dead:
            money, people = 0, 1
        elif money_dead:
            money = 0
            people = max(1, people - 2)
        else:
            people = 1
            money = max(0, money - 2)
        money_dead = money < 0
        people_dead = people <= 0
    if money_dead or people_dead or army < 0 or diplo < 0:
        return None
    # Clamp (upper only, as in sim.Game.clamp).
    money = min(100, money)
    people = min(100, people)
    army = min(100, army)
    diplo = min(100, diplo)
    return (money, people, army, diplo, capital, mobilized_north,
            mobilized_central, refused_cession, europe_contacts,
            trap_prep, guerrilla, europe_arms, city_trap, rescue_used)


# --------------------------------------------------------------------------
# Self-check: transition() vs sim.Game on random legal routes.
# --------------------------------------------------------------------------
class _NeverCollapseRng:
    def random(self):
        return 0.99


def self_check(trials=200, seed=12345):
    """Cross-validate transition() against the engine. Raises on mismatch.

    The random choices also exercise the cards -- guerrilla when
    eligible, europe_arms / city_trap once the guerrilla is held. The
    compared state is the full 14-field tuple.
    """
    rng = random.Random(seed)
    for trial in range(trials):
        game = sim.Game(rng=_NeverCollapseRng())
        state = INITIAL_STATE
        for turn in range(1, sim.NUM_TURNS + 1):
            choice = {}
            for cat in CATEGORIES:
                options = [a["id"] for a in sim.ACTIONS[cat]
                           if _unlocked(a["id"], turn)]
                choice[cat] = rng.choice(options)
            # Cards, only when legal (mirrors sim.run_game order).
            if game.card_ready("guerrilla") and rng.random() < 0.5:
                choice["guerrilla"] = True
                game.play_card("guerrilla")
            if game.card_ready("europe_arms") and rng.random() < 0.5:
                choice["europe_arms"] = True
                game.play_card("europe_arms")
            if game.card_ready("city_trap") and rng.random() < 0.5:
                choice["city_trap"] = True
                game.play_card("city_trap")
            game.play_turn(choice, choice_refuse=True)
            nxt = transition(state, turn, choice, "zero")
            if not game.alive:
                if nxt is not None:
                    raise AssertionError(
                        "trial %d turn %d: engine failed (%s) but transition "
                        "survived: %r" % (trial, turn, game.death_cause, nxt))
                break
            got = (game.money, game.people, game.army, game.diplo,
                   game.capital, game.mobilized_north,
                   game.mobilized_central, game.refused_cession,
                   min(2, game.europe_contacts), min(3, game.trap_prep),
                   game.cards["guerrilla"], game.cards["europe_arms"],
                   game.cards["city_trap"], game.rescue_used)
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


def epilogue_outcome(army, diplo, choice="capture"):
    """Mirror sim.Game.epilogue (deterministic part only)."""
    if choice != "capture":
        return {"choice": choice, "grade": "全身而退", "score": 0}
    if army >= 75:
        scale = 3
    elif army >= 55:
        scale = 2
    elif army >= 35:
        scale = 1
    else:
        scale = 0
    if scale == 0:
        return {"choice": choice, "grade": "空手而归", "score": 0}
    if diplo >= 28:
        kept = scale
    elif diplo >= 16:
        kept = max(1, scale - 1)
    else:
        return {"choice": choice, "grade": "到手又丢了", "score": 0}
    grade = {3: "全军俘获", 2: "俘获主力", 1: "抓到后卫"}[kept]
    return {"choice": choice, "grade": grade, "score": kept * 5}


def _collapse_max_money(d):
    """Collapse entries that agree on everything except money, keeping
    max money (money is weakly dominant: same legality, same events,
    same rescue availability, same overflow behaviour)."""
    best = {}
    for key, value in d.items():
        group = key[1:]
        if group not in best or key[0] > best[group][0][0]:
            best[group] = (key, value)
    return {key: value for key, value in best.values()}


def _select(items, width, objective):
    """Three-way beam selection: main ranking by objective, a 20%
    money reserve, and a 20% reserve for trap-route states (city_trap
    held, or guerrilla held with trap_prep >= 2 and capital <= 3 --
    the trap route in progress). The trap reserve is load-bearing for
    this level: the T51 gate kills every state without the trap card
    or a capital >= 4 / army >= 55 fortress, but the trap route pays
    -5 money per trap_prep for almost no immediate return, so pure
    total-score pruning eliminates the only trap-route states before
    T51 -- the same myopia the money reserve already guards against.
    Pre- and post-change beams use the same selection, so the A1
    beam-to-beam comparison stays apples-to-apples, and any route the
    beam returns is still a legal route (replay-checked)."""
    n_reserve = max(1, width // 5)
    n_card = max(1, width // 5)
    if objective == "money":
        main = sorted(items, key=lambda kv: (-kv[0][0], -_score_total(kv[0]), kv[0]))
        reserve = sorted(items, key=lambda kv: (-_score_total(kv[0]), -kv[0][0], kv[0]))
    else:
        main = sorted(items, key=lambda kv: (-_score_total(kv[0]), -kv[0][0], kv[0]))
        reserve = sorted(items, key=lambda kv: (-kv[0][0], -_score_total(kv[0]), kv[0]))
    trap_items = [kv for kv in items
                  if kv[0][12] or (kv[0][10] and kv[0][9] >= 2
                                   and kv[0][4] <= 3)]
    trap_ranked = sorted(trap_items,
                         key=lambda kv: (-_score_total(kv[0]), -kv[0][0], kv[0]))
    keep = {}
    for kv in main[:width - n_reserve - n_card]:
        keep[kv[0]] = kv[1]
    for kv in reserve[:n_reserve]:
        keep[kv[0]] = kv[1]
    for kv in trap_ranked[:n_card]:
        keep[kv[0]] = kv[1]
    if len(keep) < width:
        for kv in main:
            if len(keep) >= width:
                break
            keep.setdefault(kv[0], kv[1])
    return keep


def _prune(beam, width, objective):
    """Keep top `width` by objective, reserving 20% for highest money
    and 20% for trap-route states (see _select)."""
    beam = _collapse_max_money(beam)
    if len(beam) <= width:
        return beam
    return _select(list(beam.items()), width, objective)


def _prune_working(working, cap, objective):
    """Mid-turn prune with the same reserves as _prune."""
    working = _collapse_max_money(working)
    if len(working) <= cap:
        return working
    return _select(list(working.items()), cap, objective)


# --------------------------------------------------------------------------
# Beam search.
# --------------------------------------------------------------------------
def beam_search(width=5000, probe_mode="zero", objective="total", verbose=False,
                verify=False):
    """Beam search over 65 turns. Returns a report dict.

    Cards are branched in stage 0 (before the actions): each card taken
    or skipped when legal, in sim.run_game order. The T3 cession offer
    is always refused. If the beam empties before T65, best_total is None
    and the report records how far the beam got.

    verify: after each turn, replay every recorded (parent, choice)
    through transition() and raise on any mismatch with the recorded
    end state (debug aid for backpointer bookkeeping).
    """
    beam = {INITIAL_STATE: None}  # state -> placeholder
    parents = []  # per turn: {end_state: (parent_state, choice)}
    survivors = []
    stage_cap = max(width * 4, 1000)
    for turn in range(1, sim.NUM_TURNS + 1):
        # Stage 0: card branches.
        working = {}
        for state in beam:
            for (use_gu, use_eu, use_ct, m2, p2, a2, d2) \
                    in _card_options(state, turn):
                key = (m2, p2, a2, d2, state[4], state[5], state[6],
                       state[7], state[8], state[9], use_gu, use_eu,
                       use_ct, state[13])
                if key not in working:
                    working[key] = (state, (use_gu, use_eu, use_ct,
                                            None, None, None))
        # Stages A-C: one category each.
        for ci, category in enumerate(CATEGORIES):
            nxt = {}
            for key, (parent, partial) in working.items():
                (m, p, a, d, capital, mn, mc, ref, ec, tp, gu, eu, ct,
                 ru) = key
                for (aid, (dm, dp, da, dd)) in ACTION_TABLES[turn][category]:
                    m2, p2, a2, d2 = m + dm, p + dp, a + da, d + dd
                    capital2, mn2, mc2, ec2, tp2 = capital, mn, mc, ec, tp
                    if aid == "mobilize_north":
                        mn2 = True
                    if aid == "mobilize_central":
                        mc2 = True
                    if aid == "fortify_capital":
                        capital2 = min(5, capital + 1)
                    if aid == "trap_prep":
                        tp2 = min(3, tp + 1)
                    if aid == "europe":
                        ec2 = min(2, ec + 1)
                    if aid == "raid_supply" and gu:
                        m2 += 2  # zero mode: never ambushed; guerrilla loot
                    new_partial = list(partial)
                    new_partial[ci + 3] = aid
                    new_key = (m2, p2, a2, d2, capital2, mn2, mc2, ref,
                               ec2, tp2, gu, eu, ct, ru)
                    if new_key not in nxt:
                        nxt[new_key] = (parent, tuple(new_partial))
            working = _prune_working(nxt, stage_cap, objective)
        # Stage D: card periodic + upkeep + event + failure (+ rescue)
        # + clamp -> next beam.
        new_beam = {}
        turn_parents = {}
        for key, (parent, partial) in working.items():
            (m, p, a, d, capital, mn, mc, ref, ec, tp, gu, eu, ct,
             ru) = key
            # Card periodic (zero mode: guerrilla扩编 never triggers).
            if eu and turn % 6 == 0:
                m -= 1
                a += 2
            # Upkeep.
            u = sim.upkeep(turn)
            m, p, a, d = m + u[0], p + u[1], a + u[2], d + u[3]
            # Event (+ failure + rescue + clamp) via the helper.
            mid = (m, p, a, d, capital, mn, mc, ref, ec, tp, gu, eu,
                   ct, ru)
            end = _event_only(mid, turn)
            if end is None:
                continue
            if end not in new_beam:
                choice = {"guerrilla": partial[0],
                          "europe_arms": partial[1],
                          "city_trap": partial[2],
                          "internal": partial[3],
                          "military": partial[4],
                          "diplo": partial[5]}
                new_beam[end] = None
                turn_parents[end] = (parent, choice)
        if verify:
            for end_state, (par, ch) in turn_parents.items():
                replayed = transition(par, turn, ch, probe_mode)
                if replayed != end_state:
                    raise AssertionError(
                        "turn %d: forward %r != replay %r "
                        "for parent %r choice %r"
                        % (turn, end_state, replayed, par, ch))
        beam = _prune(new_beam, width, objective)
        parents.append({s: turn_parents[s] for s in beam})
        survivors.append(len(beam))
        if verbose:
            print("turn %d: beam %d" % (turn, len(beam)), file=sys.stderr)
        if not beam:
            break
    if not beam:
        return {"probe_mode": probe_mode, "objective": objective,
                "width": width, "best_total": None, "best_money": None,
                "best_state": None, "best_grade": None, "route": [],
                "survivors_per_turn": survivors, "final_beam_size": 0,
                "last_turn_reached": len(survivors),
                "epilogue": None, "best_no_shortfall_total": None,
                "best_no_shortfall_state": None, "t65_rating_lines": None}
    if objective == "money":
        best_state = max(beam, key=lambda s: (s[0], _score_total(s), s[1], s[4]))
    else:
        best_state = max(beam, key=lambda s: (_score_total(s), s[0], s[1], s[4]))
    route = _reconstruct(parents, best_state, probe_mode)
    # Consistency check: the replayed route must land exactly on best_state.
    if route:
        last = route[-1]
        replayed = (last["end_money"], last["end_people"], last["end_army"],
                    last["end_diplo"], last["end_capital"],
                    last["mobilized_north"], last["mobilized_central"],
                    last["refused_cession"], last["europe_contacts"],
                    last["trap_prep"], last["guerrilla"],
                    last["europe_arms"], last["city_trap"],
                    last["rescue_used"])
        if tuple(replayed) != tuple(best_state):
            raise AssertionError(
                "beam route replay %r != best_state %r" % (replayed, best_state))
    grade = sim.grade(best_state[0] + best_state[1] + best_state[2]
                      + best_state[3], best_state[0], best_state[1],
                      best_state[2], best_state[3])
    # Best final state with NO shortfall (money >= 1, the other three
    # >= 20) -- the base for the T65 rating lines (floor, per Patch 1
    # A3: floor(0.85 x total) / floor(0.70 x total)).
    no_shortfall = [s for s in beam
                    if s[0] >= 1 and s[1] >= 20 and s[2] >= 20 and s[3] >= 20]
    if no_shortfall:
        best_ns = max(no_shortfall,
                      key=lambda s: (_score_total(s), s[0], s[1], s[4]))
        ns_total = _score_total(best_ns)
        t65_lines = {"base_total": ns_total,
                     "solid": math.floor(0.85 * ns_total),
                     "steady": math.floor(0.70 * ns_total)}
    else:
        best_ns = None
        ns_total = None
        t65_lines = None
    epilogue = epilogue_outcome(best_state[2], best_state[3], "capture")
    return {"probe_mode": probe_mode, "objective": objective,
            "width": width, "best_total": _score_total(best_state),
            "best_money": best_state[0],
            "best_state": list(best_state), "best_grade": grade,
            "route": route, "survivors_per_turn": survivors,
            "final_beam_size": len(beam),
            "last_turn_reached": len(survivors), "epilogue": epilogue,
            "best_no_shortfall_total": ns_total,
            "best_no_shortfall_state": (list(best_ns) if best_ns else None),
            "t65_rating_lines": t65_lines}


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
                      "choice_guerrilla": choice.get("guerrilla", False),
                      "choice_europe_arms": choice.get("europe_arms", False),
                      "choice_city_trap": choice.get("city_trap", False),
                      "internal": choice["internal"],
                      "military": choice["military"],
                      "diplo": choice["diplo"],
                      "end_money": state[0], "end_people": state[1],
                      "end_army": state[2], "end_diplo": state[3],
                      "end_capital": state[4],
                      "mobilized_north": state[5],
                      "mobilized_central": state[6],
                      "refused_cession": state[7],
                      "europe_contacts": state[8],
                      "trap_prep": state[9],
                      "guerrilla": state[10],
                      "europe_arms": state[11],
                      "city_trap": state[12],
                      "rescue_used": state[13]})
    return route


def _cli(argv=None):
    parser = argparse.ArgumentParser(
        description="Mexico-level beam search for 《向美国复仇》"
    )
    parser.add_argument("--width", type=int, default=5000)
    parser.add_argument("--mode", choices=["zero"], default="zero")
    parser.add_argument("--objective", choices=["total", "money"], default="total")
    parser.add_argument("--out", default=None)
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--verify", action="store_true",
                        help="replay-check every recorded (parent, choice)")
    args = parser.parse_args(argv)
    if args.self_check:
        print("self_check...", flush=True)
        ok = self_check()
        print("self_check passed:", ok)
        return 0
    report = beam_search(width=args.width, probe_mode=args.mode,
                         objective=args.objective, verbose=args.verbose,
                         verify=args.verify)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        print("wrote %s" % args.out)
    summary = {k: report[k] for k in
               ("probe_mode", "objective", "width", "best_total",
                "best_money", "best_state", "best_grade", "epilogue",
                "best_no_shortfall_total", "best_no_shortfall_state",
                "t65_rating_lines", "final_beam_size", "last_turn_reached")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(_cli())

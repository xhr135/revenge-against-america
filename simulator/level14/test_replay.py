#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 14 关利比亚回归测试：日期锚点、牌链、装备、苏尔特关口、评级线、尾声。
用法：python3 test_replay.py
"""
import random
import sys
from datetime import date

import sim

FAILED = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILED.append(name)


def fresh(turn=1, **kw):
    g = sim.Game(random.Random(0))
    g.turn = turn
    for k, v in kw.items():
        setattr(g, k, v)
    return g


check("T1 date", sim.turn_date(1) == date(2009, 1, 15))
check("T77 contains civil war 2011-02-15",
      sim.turn_date(77) <= date(2011, 2, 15) < sim.turn_date(78))
check("T80 contains NATO air 2011-03-19",
      sim.turn_date(80) <= date(2011, 3, 19) < sim.turn_date(81))
check("T95 contains Tripoli fall 2011-08-21",
      sim.turn_date(95) <= date(2011, 8, 21) < sim.turn_date(96))
check("T101 contains Sirte 2011-10-20",
      sim.turn_date(101) <= date(2011, 10, 20) < sim.turn_date(102))
check("T102 contains liberation 2011-10-23",
      sim.turn_date(102) <= date(2011, 10, 23) < sim.turn_date(103))

g = fresh()
check("opening resources", (g.money, g.people, g.army, g.diplo) == (55, 45, 40, 15))
check("front/tech start", g.front == 2 and g.tech == 0)

g = fresh(turn=4, mobilized_north=True, mobilized_south=True,
          refused_peace=True, people=55)
check("tripoli ready", g.card_ready("tripoli"))
g2 = fresh(turn=4, mobilized_north=True, mobilized_south=True,
           refused_peace=True, people=49)
check("tripoli blocked by people<50", not g2.card_ready("tripoli"))
before = (g.people, g.army)
check("tripoli plays", g.play_card("tripoli"))
check("tripoli fx", (g.people, g.army) == (before[0] + 8, before[1] + 8))

g = fresh(turn=8, money=22, people=60, au_contacts=2)
g.cards["tripoli"] = True
check("au ready", g.card_ready("au"))
before = (g.money, g.army, g.diplo)
check("au plays", g.play_card("au"))
check("au fx", (g.money, g.army, g.diplo)
      == (before[0] - 18, before[1] + 20, before[2] + 2))
g2 = fresh(turn=8, money=19, people=60, au_contacts=2)
g2.cards["tripoli"] = True
check("au blocked by money<20", not g2.card_ready("au"))

g = fresh(turn=100, ambush_prep=3, front=3)
g.cards["tripoli"] = True
check("sirte ready without au", g.card_ready("sirte"))
g2 = fresh(turn=100, ambush_prep=3, front=4)
g2.cards["tripoli"] = True
check("sirte blocked by front>=4", not g2.card_ready("sirte"))
g3 = fresh(turn=102, ambush_prep=3, front=3)
g3.cards["tripoli"] = True
check("sirte blocked after T101", not g3.card_ready("sirte"))

g = fresh()
for i in range(3):
    g.play_turn({"internal": "tax", "military": "upgrade", "diplo": "au_contact"},
                choice_refuse=True)
check("tech maxed", g.tech == 3)
check("effective army bonus", g.effective_army() == g.army + 6)
check("tech names", sim.TECH_NAMES == ["防空导弹", "多管火箭炮", "地下指挥所"])

g = fresh(turn=3)
check("refuse peace", g.event(True) == "refuse_peace" and g.refused_peace)
g = fresh(turn=3)
check("accept loses", g.event(False) == "surrendered" and not g.alive)

g = fresh(turn=85)
g.cards["au"] = True
check("au mediation", g.event(True) == "au_mediation")

g = fresh(turn=101, army=50)
g.cards["sirte"] = True
before = (g.money, g.people, g.diplo)
check("sirte trap", g.event(True) == "sirte_trap")
check("sirte fx", (g.money, g.people, g.diplo)
      == (before[0] + 6, before[1] + 8, before[2] + 6))
g = fresh(turn=101, army=62, front=4)
check("sirte held by fortress", g.event(True) == "sirte_held")
g = fresh(turn=101, army=40, front=2)
check("sirte rout", g.event(True) == "sirte_rout" and g.alive)

g = fresh(turn=10, money=-3, people=50)
g.check_fail()
check("rescue money", g.alive and g.money == 0 and g.rescue_used)
g = fresh(turn=102, money=-3, people=50)
g.check_fail()
check("rescue banned T102", not g.alive and g.death_cause == "bankrupt")
g = fresh(turn=10, army=-1)
g.check_fail()
check("rescue does not save army", not g.alive)

check("grade high", sim.grade(318, 50, 50, 50, 50) == "根基已固")
check("grade high-1", sim.grade(317, 50, 50, 50, 50) == "勉强稳住")
check("grade mid", sim.grade(262, 50, 50, 50, 50) == "勉强稳住")
check("grade low", sim.grade(261, 50, 50, 50, 50) == "根基不稳")
check("grade short-board", sim.grade(318, 50, 50, 50, 10) == "勉强稳住")

g = fresh(army=80, diplo=60)
check("epilogue best", g.epilogue("capture") == ("大仇得报", 15))
g = fresh(army=80, diplo=40)
check("epilogue mid", g.epilogue("capture") == ("反击主力", 10))
g = fresh(army=80, diplo=10)
check("epilogue lost", g.epilogue("capture") == ("到手又丢了", 0))
g = fresh(army=20, diplo=60)
check("epilogue empty", g.epilogue("capture") == ("空手而归", 0))
check("epilogue consolidate", g.epilogue("consolidate") == ("全身而退", 0))

g = fresh()
try:
    g.play_turn({"internal": "drill", "military": "drill", "diplo": "au_contact"})
    check("illegal action rejected", False)
except ValueError:
    check("illegal action rejected", True)

# ------------------------------------------------------------ 回合变化
# （复制第 1 关 v2.8，第二批；每条新规则 ≥3 项：窗口内 / 窗口外 / 边界）
_st = {"army": 40, "diplo": 15, "tech": 0}

check("militia in T40", sim.action_unlocked("militia_guard", 40, _st))
check("militia in T69", sim.action_unlocked("militia_guard", 69, _st))
check("militia out T39", not sim.action_unlocked("militia_guard", 39, _st))
check("militia out T70", not sim.action_unlocked("militia_guard", 70, _st))
check("militia locked army>=70",
      not sim.action_unlocked("militia_guard", 50, {"army": 70, "diplo": 15}))
check("militia free army=69",
      sim.action_unlocked("militia_guard", 50, {"army": 69, "diplo": 15}))
_m = sim.ACTION_BY_ID["militia_guard"]["fx"]
_d = sim.ACTION_BY_ID["drill"]["fx"]
check("militia strictly weaker than drill",
      _m[0] < _d[0] and _m[2] < _d[2] and _m[1] <= _d[1] and _m[3] <= _d[3])

check("un_appeal in T85", sim.action_unlocked("un_appeal", 85, _st))
check("un_appeal in T102", sim.action_unlocked("un_appeal", 102, _st))
check("un_appeal out T84", not sim.action_unlocked("un_appeal", 84, _st))
check("un_appeal locked diplo>=90",
      not sim.action_unlocked("un_appeal", 90, {"army": 40, "diplo": 90}))
check("un_appeal free diplo=89",
      sim.action_unlocked("un_appeal", 90, {"army": 40, "diplo": 89}))
_u = sim.ACTION_BY_ID["un_appeal"]["fx"]
_un = sim.ACTION_BY_ID["un"]["fx"]
check("un_appeal strictly weaker than un",
      _u[0] <= _un[0] and _u[1] <= _un[1] and _u[3] < _un[3])

check("drill locked T80", not sim.action_unlocked("drill", 80, _st))
check("drill locked T84", not sim.action_unlocked("drill", 84, _st))
check("drill free T79", sim.action_unlocked("drill", 79, _st))
check("drill free T85", sim.action_unlocked("drill", 85, _st))

g = fresh(turn=82, money=50, people=50, army=50, diplo=50)
try:
    g.play_turn({"internal": "tax", "military": "drill", "diplo": "un"})
    check("locked drill raises", False)
except ValueError:
    check("locked drill raises", True)
g = fresh(turn=39, money=50, people=50, army=50, diplo=50)
try:
    g.play_turn({"internal": "tax", "military": "militia_guard",
                 "diplo": "un"})
    check("militia out of window raises", False)
except ValueError:
    check("militia out of window raises", True)
g = fresh(turn=82, money=50, people=50, army=50, diplo=50)
try:
    g.play_turn({"internal": "tax", "military": "fortify", "diplo": "un"})
    check("fortify works while drill locked", True)
except ValueError:
    check("fortify works while drill locked", False)

_ok_cols = True
_ok_cols_hi = True
for _t in range(1, sim.NUM_TURNS + 1):
    _av = sim.available_actions(_t, {"army": 40, "diplo": 15, "tech": 0})
    _av_hi = sim.available_actions(_t, {"army": 99, "diplo": 99, "tech": 3})
    if any(len(v) < 3 for v in _av.values()):
        _ok_cols = False
    if any(len(v) < 3 for v in _av_hi.values()):
        _ok_cols_hi = False
check(">=3 available per column every turn", _ok_cols)
check(">=3 available per column (army/diplo 99)", _ok_cols_hi)
_ok_cards = True
for _t in range(1, sim.NUM_TURNS + 1):
    for _aid in ("mobilize_north", "mobilize_south", "au_contact",
                 "ambush_prep"):
        if not sim.action_unlocked(_aid, _t, _st):
            _ok_cards = False
check("card-prereq actions never locked", _ok_cards)

# 修订版：整训/交涉两条弱化已撤，恢复原值（原窗口内/边界/窗口外都查）
check("drill fx restored T85", sim.effective_fx("drill", 85) == (-3, 0, 4, 0))
check("drill fx restored T102", sim.effective_fx("drill", 102) == (-3, 0, 4, 0))
check("drill fx restored T84", sim.effective_fx("drill", 84) == (-3, 0, 4, 0))
check("negotiate fx restored T70", sim.effective_fx("negotiate", 70) == (2, -1, 0, 3))
check("negotiate fx restored T84", sim.effective_fx("negotiate", 84) == (2, -1, 0, 3))
check("negotiate fx restored T69", sim.effective_fx("negotiate", 69) == (2, -1, 0, 3))
check("negotiate fx restored T85", sim.effective_fx("negotiate", 85) == (2, -1, 0, 3))
check("industry fx T77", sim.effective_fx("industry", 77) == (3, 0, 0, -2))
check("industry fx T102", sim.effective_fx("industry", 102) == (3, 0, 0, -2))
check("industry fx T76", sim.effective_fx("industry", 76) == (6, 0, 0, -1))
check("raid fx unchanged T77",
      sim.effective_fx("raid_supply", 77) == (3, -1, 2, -2))

# 修订版：整训/交涉改名随效果变化一并删除，全程原名
check("no rename drill T85",
      sim.action_display_name("drill", 85) == "整训正规军")
check("no rename drill T102",
      sim.action_display_name("drill", 102) == "整训正规军")
check("no rename drill T84",
      sim.action_display_name("drill", 84) == "整训正规军")
check("no rename negotiate T70",
      sim.action_display_name("negotiate", 70) == "与华盛顿交涉")
check("no rename negotiate T84",
      sim.action_display_name("negotiate", 84) == "与华盛顿交涉")
check("no rename negotiate T69",
      sim.action_display_name("negotiate", 69) == "与华盛顿交涉")
check("rename industry T77",
      sim.action_display_name("industry", 77) == "内战后的石油出口")
check("rename industry T76",
      sim.action_display_name("industry", 76) == "石油出口")

_frozen = True
for _t in range(1, 20):
    if (sim.action_unlocked("militia_guard", _t, _st)
            or sim.action_unlocked("un_appeal", _t, _st)
            or not sim.action_unlocked("drill", _t, _st)):
        _frozen = False
    for _aid, _a in sim.ACTION_BY_ID.items():
        if _aid in ("industry",):
            continue
        if sim.effective_fx(_aid, _t) != _a["fx"]:
            _frozen = False
        if sim.action_display_name(_aid, _t) != _a["name"]:
            _frozen = False
check("chapter 1 frozen T1-19", _frozen)

# 评级边界（修订版新线 = ⌊0.85×375⌋/⌊0.70×375⌋ = 318/262，改后束搜索
# 最优 375，zero 模式，宽 5,000 最优 374、宽 10,000 最优 375 取较高者；
# 基线束最优 374/375，等号通过）
check("grade hi", sim.grade(318, 50, 50, 50, 50) == "根基已固")
check("grade hi-1", sim.grade(317, 50, 50, 50, 50) == "勉强稳住")
check("grade lo", sim.grade(262, 50, 50, 50, 50) == "勉强稳住")
check("grade lo-1", sim.grade(261, 50, 50, 50, 50) == "根基不稳")

for strategy in sim.REASONABLE + ["no_cards", "random"]:
    r = sim.run_game(strategy, 7)
    check(f"smoke {strategy}", isinstance(r["survived"], bool))

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1)
print("ALL PASS")

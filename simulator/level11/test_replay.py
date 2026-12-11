#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 11 关巴拿马回归测试：python3 test_replay.py"""
import random
import sys
from datetime import date, timedelta

import sim

FAILED = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILED.append(name)


def fresh(seed=0):
    return sim.Game(random.Random(seed))


def main():
    # 时间锚点
    check("T1 date", sim.turn_date(1) == date(1988, 1, 1))
    check("indictment in T4", sim.turn_date(4) <= date(1988, 2, 4)
          < sim.turn_date(4) + timedelta(days=10))
    check("march coup in T8", sim.turn_date(8) <= date(1988, 3, 16)
          < sim.turn_date(8) + timedelta(days=10))
    check("election in T50", sim.turn_date(50) <= date(1989, 5, 7)
          < sim.turn_date(50) + timedelta(days=10))
    check("giroldi coup in T65", sim.turn_date(65) <= date(1989, 10, 3)
          < sim.turn_date(65) + timedelta(days=10))
    check("invasion in T72", sim.turn_date(72) <= date(1989, 12, 20)
          < sim.turn_date(72) + timedelta(days=10))
    check("nunciature in T73", sim.turn_date(73) <= date(1989, 12, 24)
          < sim.turn_date(73) + timedelta(days=10))
    check("T76 date", sim.turn_date(76) == date(1990, 1, 20))

    # 开局数值（任务书给定）
    g = fresh()
    check("initial", (g.money, g.people, g.army, g.diplo) == (50, 40, 35, 20))
    check("defense start", g.defense == 1)

    # 牌链：动员 2 次 + T18 拒绝劝降后化整为零牌可打
    g = fresh(1)
    g.play_turn({"internal": "mobilize", "military": "drill",
                 "diplo": "contact_latin"})
    g.play_turn({"internal": "mobilize", "military": "drill",
                 "diplo": "contact_latin"})
    for _ in range(15):
        g.play_turn({"internal": "tax", "military": "drill",
                     "diplo": "europe"})
    # 到 T18：拒绝劝降
    check("at T18", g.turn == 18)
    g.play_turn({"internal": "tax", "military": "drill", "diplo": "europe"},
                choice_refuse=True)
    check("refused offer", g.refused_offer)
    g.people = max(g.people, 55)
    check("guerrilla ready T19", g.card_ready("guerrilla"))
    army_before, money_before = g.army, g.money
    people_before = g.people
    check("play guerrilla", g.play_card("guerrilla"))
    check("guerrilla fx", g.army == min(100, army_before + 20)
          and g.money == money_before - 8
          and g.people == min(100, people_before + 15))
    g.contacts = 2
    g.money = max(g.money, 55)
    g.people = max(g.people, 55)
    check("canal ready", g.card_ready("canal"))
    army_before, money_before = g.army, g.money
    check("play canal", g.play_card("canal"))
    check("canal fx", g.army == min(100, army_before + 20)
          and g.money == money_before - 12 and g.diplo >= 20)

    # 接受劝降即输
    g = fresh(2)
    g.turn = 18
    g.event(choice_refuse=False)
    check("accept offer loses", not g.alive and g.death_cause == "surrendered")

    # 没拿化整为零牌：T72 入侵即输
    g = fresh(3)
    g.turn = 72
    g.event()
    check("no guerrilla -> invaded", not g.alive
          and g.death_cause == "invaded")

    # 隐藏牌：化整为零牌 + 撤退通道>=3 + 防线<=3，T73 使馆关口守住
    g = fresh(4)
    g.cards["guerrilla"] = True
    g.trap_prep = 3
    g.defense = 3
    g.army = 50
    g.turn = 73
    check("nunciature ready", g.card_ready("nunciature"))
    check("play nunciature", g.play_card("nunciature"))
    check("nunciature safe holds", g.event() == "nunciature_safe" and g.alive)

    # 防线堆到 4 则隐藏牌不可打
    g = fresh(5)
    g.cards["guerrilla"] = True
    g.trap_prep = 3
    g.defense = 4
    g.turn = 40
    check("nunciature blocked by fortify", not g.card_ready("nunciature"))

    # 无运河杠杆无使馆：T73 被堵在总统府被捕
    g = fresh(6)
    g.turn = 73
    check("captured", g.event() == "captured" and not g.alive
          and g.death_cause == "captured")

    # 有运河杠杆牌：T73 谈判守住
    g = fresh(7)
    g.cards["guerrilla"] = True
    g.cards["canal"] = True
    g.turn = 73
    check("canal holds", g.event() == "canal_holds" and g.alive)

    # 大选被宣布无效：民心/金钱见底才爆发骚乱
    g = fresh(8)
    g.turn = 50
    g.people, g.money = 15, 3
    check("unrest when broke", g.event() == "unrest" and not g.alive)
    g = fresh(9)
    g.turn = 50
    g.people, g.money = 40, 30
    check("election survivable", g.event() == "election_annulled" and g.alive)

    # 绝境求生：救金钱崩盘，T76 禁用
    g = fresh(10)
    g.money = -3
    g.check_fail()
    check("rescue saves money", g.alive and g.rescue_used and g.money == 0)
    g = fresh(11)
    g.turn = sim.NUM_TURNS
    g.money = -3
    g.check_fail()
    check("rescue banned T76", not g.alive and g.death_cause == "bankrupt")

    # 非法行动报错
    g = fresh(12)
    try:
        g.play_turn({"internal": "drill", "military": "drill",
                     "diplo": "contact_latin"})
        check("illegal action raises", False)
    except ValueError:
        check("illegal action raises", True)

    # 尾声：军事定规模，外交定保住；古巴公开接纳是加分
    g = fresh(13)
    g.army, g.diplo, g.people = 95, 50, 60
    check("epilogue best + Cuba", g.epilogue("escape")
          == ("整支队伍逃往古巴，卡斯特罗公开接纳", 20))
    g.army, g.diplo = 95, 10
    check("epilogue lost ground", g.epilogue("escape") == ("到手又丢了", 0))
    g.army, g.diplo = 20, 60
    check("epilogue empty", g.epilogue("escape") == ("空手而归", 0))
    check("epilogue consolidate", g.epilogue("consolidate") == ("全身而退", 0))

    # 评级线（束搜索最优的 85%/70%，补丁 1 定；见 §行动随回合变化），短板只降一档
    # [GRADE_LINES] 由束搜索后更新
    check("grade hi", sim.grade(338, 50, 50, 90, 44) == "根基已固")
    check("grade hi-1", sim.grade(337, 50, 50, 90, 44) == "勉强稳住")
    check("grade lo", sim.grade(278, 40, 50, 80, 23) == "勉强稳住")
    check("grade lo-1", sim.grade(277, 40, 50, 80, 23) == "根基不稳")
    check("grade mid shortfall", sim.grade(300, 50, 50, 90, 3) == "根基不稳")
    check("grade low", sim.grade(255, 40, 50, 80, 22) == "根基不稳")
    check("grade shortboard", sim.grade(350, 0, 70, 100, 90) == "勉强稳住")


    # ---- 行动随回合变化（复制第 1 关 v2.8 结构）----
    st = {"money": 50, "people": 60, "army": 30, "diplo": 30, "defense": 2}
    # 新增行动 1：运河区民兵夜训（军事，T30–49，军事 <70）
    check("night_drill in T30", sim.action_unlocked("night_drill", 30, st))
    check("night_drill in T49", sim.action_unlocked("night_drill", 49, st))
    check("night_drill out T29", not sim.action_unlocked("night_drill", 29, st))
    check("night_drill out T50", not sim.action_unlocked("night_drill", 50, st))
    st_hi = dict(st, army=80)
    check("night_drill locked army>=70",
          not sim.action_unlocked("night_drill", 40, st_hi))
    check("night_drill strictly weaker than disperse",
          sim.effective_fx("night_drill", 40) == (-4, 1, 2, 0)
          and sim.effective_fx("disperse", 40) == (-4, 1, 3, 0))
    # 新增行动 2：向不结盟运动申诉（外交，T65–76，外交 <90）
    check("nonaligned in T65", sim.action_unlocked("nonaligned", 65, st))
    check("nonaligned in T76", sim.action_unlocked("nonaligned", 76, st))
    check("nonaligned out T64", not sim.action_unlocked("nonaligned", 64, st))
    st_hi_d = dict(st, diplo=95)
    check("nonaligned locked diplo>=90",
          not sim.action_unlocked("nonaligned", 70, st_hi_d))
    check("nonaligned strictly weaker than europe",
          sim.effective_fx("nonaligned", 70) == (-2, 2, 0, 1)
          and sim.effective_fx("europe", 70) == (-2, 3, 0, 2))
    # 上锁窗口：操练国防军 T74–76 上锁（最后通牒后全面封锁），3 回合
    check("drill locked T74", not sim.action_unlocked("drill", 74, st))
    check("drill locked T76", not sim.action_unlocked("drill", 76, st))
    check("drill free T73", sim.action_unlocked("drill", 73, st))
    g = fresh(20)
    g.turn = 75
    try:
        g.play_turn({"internal": "tax", "military": "drill",
                     "diplo": "europe"})
        check("locked drill raises", False)
    except ValueError:
        check("locked drill raises", True)
    g = fresh(21)
    g.turn = 20
    try:
        g.play_turn({"internal": "tax", "military": "night_drill",
                     "diplo": "europe"})
        check("night_drill out of window raises", False)
    except ValueError:
        check("night_drill out of window raises", True)
    # 每列每回合至少留 3 个可选行动（上锁不锁掉整列）
    ok_cols = True
    for t in range(1, 77):
        for cat, ids in sim.available_actions(t, st).items():
            if len(ids) < 3:
                ok_cols = False
    check(">=3 available per column every turn", ok_cols)
    ok_cols_hi = True
    for t in range(1, 77):
        for cat, ids in sim.available_actions(
                t, {"money": 50, "people": 60, "army": 99, "diplo": 99,
                    "defense": 2}).items():
            if len(ids) < 3:
                ok_cols_hi = False
    check(">=3 available per column (army/diplo 99)", ok_cols_hi)
    # 牌前置行动永不上锁（T72–T73 之间也不锁）
    ok_cards = True
    for t in range(1, 77):
        for aid in ("mobilize", "contact_latin", "retreat"):
            if not sim.action_unlocked(aid, t, st):
                ok_cards = False
    check("card-prereq actions never locked", ok_cards)
    # 效果变化 1：赈济 T30–49 民心 +7→+6（只改一个数字）
    check("relief fx T30", sim.effective_fx("relief", 30) == (-6, 6, 0, 0))
    check("relief fx T49", sim.effective_fx("relief", 49) == (-6, 6, 0, 0))
    check("relief fx T29", sim.effective_fx("relief", 29) == (-6, 7, 0, 0))
    check("relief fx T50", sim.effective_fx("relief", 50) == (-6, 7, 0, 0))
    # 效果变化 2：巡逻运河区 T50–64 军事 +3→+2
    check("patrol fx T50", sim.effective_fx("patrol", 50) == (-3, 2, 2, 0))
    check("patrol fx T64", sim.effective_fx("patrol", 64) == (-3, 2, 2, 0))
    check("patrol fx T49", sim.effective_fx("patrol", 49) == (-3, 2, 3, 0))
    check("patrol fx T65", sim.effective_fx("patrol", 65) == (-3, 2, 3, 0))
    # 效果变化 3：化整为零部署 T65–76 军事 +3→+2
    check("disperse fx T65", sim.effective_fx("disperse", 65) == (-4, 1, 2, 0))
    check("disperse fx T76", sim.effective_fx("disperse", 76) == (-4, 1, 2, 0))
    check("disperse fx T64", sim.effective_fx("disperse", 64) == (-4, 1, 3, 0))
    # 改名：名改了数值一定也变了，窗口外恢复原名
    check("rename relief T30",
          sim.action_display_name("relief", 30) == "制裁下的赈济")
    check("rename relief T29",
          sim.action_display_name("relief", 29) == "赈济贫民与分发粮食")
    check("rename patrol T50",
          sim.action_display_name("patrol", 50) == "增兵下的运河巡逻")
    check("rename patrol T65",
          sim.action_display_name("patrol", 65) == "巡逻运河区")
    check("rename disperse T65",
          sim.action_display_name("disperse", 65) == "政变后的化整为零部署")
    check("rename disperse T64",
          sim.action_display_name("disperse", 64) == "化整为零部署")
    # 第 1 章冻结：T1–17 没有任何回合变化生效
    frozen = True
    for t in range(1, 18):
        for aid in sim.ACTION_BY_ID:
            if sim.effective_fx(aid, t) != sim.ACTION_BY_ID[aid]["fx"]:
                frozen = False
            if sim.action_display_name(aid, t) != sim.ACTION_BY_ID[aid]["name"]:
                frozen = False
            if aid in ("drill", "mobilize", "contact_latin", "retreat") \
                    and not sim.action_unlocked(aid, t, st):
                frozen = False
        if sim.action_unlocked("night_drill", t, st) \
                or sim.action_unlocked("nonaligned", t, st):
            frozen = False
    check("chapter 1 frozen T1-17", frozen)
    # 窗口内实战：T75 军事行动不能选操练，但能选巡逻
    g = fresh(22)
    g.turn = 75
    g.money, g.people, g.army, g.diplo = 60, 60, 40, 40
    g.play_turn({"internal": "tax", "military": "patrol",
                 "diplo": "europe"})
    check("patrol T75 in game",
          g.alive and g.action_counts["patrol"] == 1)

    # 整局冒烟
    ok = True
    for strategy in sim.REASONABLE + ["no_cards", "random"]:
        for seed in range(20):
            r = sim.run_game(strategy, seed)
            if r["survived"] and "epilogue" not in r:
                ok = False
    check("full-game smoke 160 games", ok)

    if FAILED:
        print("FAILED:", FAILED)
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()

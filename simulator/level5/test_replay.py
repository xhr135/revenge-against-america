#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 5 关墨西哥回归测试：python3 test_replay.py"""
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
    check("T1 date", sim.turn_date(1) == date(1846, 4, 25))
    t65 = sim.turn_date(65)
    check("T65 contains treaty", t65 <= date(1848, 2, 2) < t65 + timedelta(days=10))
    check("Monterrey in T15", sim.turn_date(15) <= date(1846, 9, 21)
          < sim.turn_date(15) + timedelta(days=10))
    check("Buena Vista in T31", sim.turn_date(31) <= date(1847, 2, 22)
          < sim.turn_date(31) + timedelta(days=10))
    check("Chapultepec in T51", sim.turn_date(51) <= date(1847, 9, 13)
          < sim.turn_date(51) + timedelta(days=10))

    # 开局数值（任务书给定）
    g = fresh()
    check("initial", (g.money, g.people, g.army, g.diplo) == (30, 60, 40, 25))

    # 牌链：动员北部+中部、联络欧洲两次、T3 拒绝割地后游击战可打
    g = fresh(1)
    g.play_turn({"internal": "mobilize_north", "military": "drill",
                 "diplo": "europe"})
    g.play_turn({"internal": "mobilize_central", "military": "drill",
                 "diplo": "europe"})
    g.play_turn({"internal": "tax", "military": "drill", "diplo": "church"},
                choice_refuse=True)
    check("refused cession", g.refused_cession)
    check("guerrilla ready T4", g.card_ready("guerrilla"))
    check("play guerrilla", g.play_card("guerrilla"))
    g.money = max(g.money, 25)
    g.people = max(g.people, 55)
    check("europe arms ready", g.card_ready("europe_arms"))
    army_before, money_before = g.army, g.money
    check("play europe arms", g.play_card("europe_arms"))
    check("europe arms fx", g.army == min(100, army_before + 25)
          and g.money == money_before - 18)

    # 接受割地即输
    g = fresh(2)
    g.turn = 3
    g.event(choice_refuse=False)
    check("ceded loses", not g.alive and g.death_cause == "ceded")

    # 隐藏牌：游击战 + 巷战布防>=3 + 首都防线<=3，T51 陷阱触发
    g = fresh(3)
    g.cards["guerrilla"] = True
    g.trap_prep = 3
    g.capital = 3
    g.turn = 51
    check("city trap ready", g.card_ready("city_trap"))
    check("play city trap", g.play_card("city_trap"))
    check("capital trap holds", g.event() == "capital_trap" and g.alive)

    # 死守城外防线（防线 4）则隐藏牌不可打
    g = fresh(4)
    g.cards["guerrilla"] = True
    g.trap_prep = 3
    g.capital = 4
    g.turn = 40
    check("trap blocked by fortress", not g.card_ready("city_trap"))

    # 无陷阱且防线/军事不足：首都陷落
    g = fresh(5)
    g.turn = 51
    g.army = 40
    g.capital = 2
    check("capital falls", g.event() == "capital_fall" and not g.alive)

    # 无陷阱但防线+军事足够：苦守
    g = fresh(6)
    g.turn = 51
    g.army = 60
    g.capital = 4
    check("capital held", g.event() in ("capital_held", "capital_held_costly")
          and g.alive)

    # 绝境求生：救金钱崩盘，T65 禁用
    g = fresh(7)
    g.money = -3
    g.check_fail()
    check("rescue saves money", g.alive and g.rescue_used and g.money == 0)
    g = fresh(8)
    g.turn = sim.NUM_TURNS
    g.money = -3
    g.check_fail()
    check("rescue banned T65", not g.alive and g.death_cause == "bankrupt")

    # 非法行动报错
    g = fresh(9)
    try:
        g.play_turn({"internal": "drill", "military": "drill", "diplo": "europe"})
        check("illegal action raises", False)
    except ValueError:
        check("illegal action raises", True)

    # 尾声：军事定规模，外交定保住
    g = fresh(10)
    g.army, g.diplo = 80, 30
    check("epilogue best", g.epilogue("capture") == ("全军俘获", 15))
    g.army, g.diplo = 80, 10
    check("epilogue lost loot", g.epilogue("capture") == ("到手又丢了", 0))
    g.army, g.diplo = 20, 60
    check("epilogue empty", g.epilogue("capture") == ("空手而归", 0))
    check("epilogue consolidate", g.epilogue("consolidate") == ("全身而退", 0))

    # 评级线 262/216（零模式束搜索无短板最优 309 的 85%/70% 下取整），短板只降一档
    check("grade hi", sim.grade(262, 50, 50, 90, 72) == "根基已固")
    check("grade hi boundary", sim.grade(261, 50, 50, 90, 71) == "勉强稳住")
    check("grade mid", sim.grade(216, 60, 60, 90, 6) == "根基不稳")
    check("grade mid clean", sim.grade(216, 40, 50, 80, 46) == "勉强稳住")
    check("grade low", sim.grade(215, 40, 50, 80, 45) == "根基不稳")
    check("grade shortboard", sim.grade(262, 0, 70, 100, 92) == "勉强稳住")

    # ---- v2.10 行动随回合变化（复制第 1 关 v2.8）----
    # 分章（第 1 章 T1-14 冻结，章名与边界）
    check("chapter 1", sim.chapter_name(1) == "桑顿事件与蒙特雷之前")
    check("chapter 1 end", sim.chapter_name(14) == "桑顿事件与蒙特雷之前")
    check("chapter 2 start", sim.chapter_name(15) == "蒙特雷至布埃纳维斯塔")
    check("chapter 2 end", sim.chapter_name(31) == "蒙特雷至布埃纳维斯塔")
    check("chapter 3 start", sim.chapter_name(32) == "韦拉克鲁斯登陆至首都决战前")
    check("chapter 3 end", sim.chapter_name(50) == "韦拉克鲁斯登陆至首都决战前")
    check("chapter 4 start", sim.chapter_name(51) == "墨西哥城决战与条约")
    check("chapter 4 end", sim.chapter_name(65) == "墨西哥城决战与条约")

    # 新行动雨季留守：只在 T45-50 出现，严格弱于山地巡逻
    check("rainy hold locked T44", not sim.action_unlocked("rainy_hold", 44))
    check("rainy hold open T45", sim.action_unlocked("rainy_hold", 45))
    check("rainy hold open T50", sim.action_unlocked("rainy_hold", 50))
    check("rainy hold locked T51", not sim.action_unlocked("rainy_hold", 51))
    check("rainy hold weaker than patrol",
          sim.effective_fx("rainy_hold", 47) == (-3, 1, 2, 0)
          and sim.effective_fx("patrol", 40) == (-3, 2, 3, 0))
    g = fresh(20)
    g.turn = 44
    try:
        g.play_turn({"internal": "tax", "military": "rainy_hold",
                     "diplo": "europe"})
        check("rainy hold locked raises T44", False)
    except ValueError:
        check("rainy hold locked raises T44", True)

    # 上锁窗口：山地巡逻 T45-50 消失，窗口外恢复；每列不少于 3 个可选
    check("patrol open T44", sim.action_unlocked("patrol", 44))
    check("patrol locked T45", not sim.action_unlocked("patrol", 45))
    check("patrol locked T50", not sim.action_unlocked("patrol", 50))
    check("patrol open T51", sim.action_unlocked("patrol", 51))
    check("military options T47 >= 3",
          len([a for a in sim.ACTIONS["military"]
               if sim.action_unlocked(a["id"], 47)]) >= 3)
    g = fresh(21)
    g.turn = 47
    try:
        g.play_turn({"internal": "tax", "military": "patrol",
                     "diplo": "europe"})
        check("patrol locked raises T47", False)
    except ValueError:
        check("patrol locked raises T47", True)
    # 锁期内雨季留守可正常打出（计入行动次数）
    g = fresh(22)
    g.turn = 47
    g.play_turn({"internal": "tax", "military": "rainy_hold",
                 "diplo": "europe"})
    check("rainy hold plays T47", g.action_counts["rainy_hold"] == 1)

    # 赈济削弱 T15-31：民心 +7 -> +6（巡逻削弱已砍，见 sim.py 注）
    check("relief fx T14", sim.effective_fx("relief", 14) == (-6, 7, 0, 0))
    check("relief fx T15", sim.effective_fx("relief", 15) == (-6, 6, 0, 0))
    check("relief fx T31", sim.effective_fx("relief", 31) == (-6, 6, 0, 0))
    check("relief fx T32", sim.effective_fx("relief", 32) == (-6, 7, 0, 0))
    check("relief renamed T20",
          sim.action_display_name("relief", 20) == "缺粮的赈济")
    check("relief name restored T40",
          sim.action_display_name("relief", 40) == "赈济难民")

    # 教会削弱 T32-50：民心 +3 -> +2，外交 +2 不动
    check("church fx T31", sim.effective_fx("church", 31) == (-2, 3, 0, 2))
    check("church fx T32", sim.effective_fx("church", 32) == (-2, 2, 0, 2))
    check("church fx T50", sim.effective_fx("church", 50) == (-2, 2, 0, 2))
    check("church fx T51", sim.effective_fx("church", 51) == (-2, 3, 0, 2))
    check("church renamed T40",
          sim.action_display_name("church", 40) == "政教风波后的争取")
    check("church name restored T20",
          sim.action_display_name("church", 20) == "争取教会与地方实力派")

    # 操练削弱 T51-65：军事 +4 -> +3（含 T51，行动结算在决战事件之前）
    check("drill fx T50", sim.effective_fx("drill", 50) == (-3, 0, 4, 0))
    check("drill fx T51", sim.effective_fx("drill", 51) == (-3, 0, 3, 0))
    check("drill fx T65", sim.effective_fx("drill", 65) == (-3, 0, 3, 0))
    check("drill renamed T60",
          sim.action_display_name("drill", 60) == "残军操练")
    check("drill name restored T40",
          sim.action_display_name("drill", 40) == "操练新军")

    # 白银 T32 减半仍在（effective_fx 收口后的回归）
    check("silver fx T31", sim.effective_fx("silver_trade", 31) == (6, 0, 0, -1))
    check("silver fx T32", sim.effective_fx("silver_trade", 32) == (3, 0, 0, -1))
    # 巡逻未被削弱（改名与数值都不动）
    check("patrol fx unweakened T20",
          sim.effective_fx("patrol", 20) == (-3, 2, 3, 0))
    check("patrol name unchanged T20",
          sim.action_display_name("patrol", 20) == "山地巡逻与护送")

    # 互斥路线四项检查（警告第 1 条）
    # (a) 防线能停在 3：加固 1 次到 3，隐藏牌仍可达成
    g = fresh(30)
    g.cards["guerrilla"] = True
    g.trap_prep = 3
    g.capital = 2
    g.turn = 40
    g.play_turn({"internal": "tax", "military": "fortify_capital",
                 "diplo": "europe"})
    check("fortress stops at 3", g.capital == 3)
    check("trap still ready at capital 3", g.card_ready("city_trap"))
    # (b) 防线能堆到 4+：再加固 1 次到 4
    g.play_turn({"internal": "tax", "military": "fortify_capital",
                 "diplo": "europe"})
    check("fortress reaches 4", g.capital == 4)
    # (c) 修到 4+ 仍封死隐藏牌
    check("trap blocked at capital 4", not g.card_ready("city_trap"))
    # (d) T51 三档判定与军事门槛不动：惨胜档（防线 2 + 军事 80 = 96）
    g = fresh(31)
    g.turn = 51
    g.army = 80
    g.capital = 2
    check("capital held costly", g.event() == "capital_held_costly"
          and g.alive and g.capital == 1)
    # (d) 陷阱分支优先于防线分支，但军事 <20 仍陷落
    g = fresh(32)
    g.cards["guerrilla"] = True
    g.trap_prep = 3
    g.capital = 3
    g.turn = 51
    g.play_card("city_trap")
    g.army = 15
    check("trap needs army 20", g.event() == "capital_fall"
          and not g.alive)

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

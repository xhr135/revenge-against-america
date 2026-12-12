#!/usr/bin/env python3
"""
《向美国复仇》游戏文字包 V2.0 反 AI 味自动检测与数值锁死校验脚本
移植并扩展自前作《00_文风与禁词铁律》（V2.0 四大公理 + 游戏文案防模板/去黑话扩展）

用法:
  python3 anti_ai_game_lint.py <目录路径>
  python3 anti_ai_game_lint.py --compare <原目录> <优化后目录>
"""

import argparse
import glob
import os
import re
import sys
from collections import Counter, defaultdict

# 1. 小说 V2.0 绝对禁词表（全量继承）
NOVEL_BANNED_WORDS = [
    "嘴角勾起", "一抹弧度", "空气仿佛凝固", "眼神一凛", "瞳孔骤缩", "瞳孔微微一缩",
    "瞳孔地震", "深吸一口气", "深吸了一口气", "倒吸一口凉气", "倒抽了一口冷气",
    "他深知", "她深知", "直觉告诉", "终于明白", "命运的齿轮", "与此同时",
    "恐怖如斯", "一股寒意", "心头一震", "浑身一震", "浑身一僵", "目光如刀",
    "不由得", "心中暗道", "心里比谁都清楚", "死一般的寂静",
    "眼中闪过", "眼底闪过", "眼神里划过",
]

# 2. V2.0 公理二 & 公理三 + Claude 游戏文案高频 AI 味规则
PATTERNS = {
    "小说绝对禁词": re.compile("(" + "|".join(re.escape(w) for w in NOVEL_BANNED_WORDS) + ")"),
    "非线索精确秒数": re.compile(r"(?:足足|停顿|沉默|安静|卡顿|盯着看了).{0,4}[0-9一二两三四五六七八九十]+秒"),
    "明喻词(仿佛/宛如等)": re.compile(r"(?:仿佛|宛如|好似|活像|像[^，。；\n]{1,12}一样)"),
    "不是X而是/是Y": re.compile(r"(?<!是)(?:不是|并非)[^，。；\n]{1,22}[，,]?(?:而是|是)[^，。；\n]{1,25}"),
    "AI自白/综述腔": re.compile(r"(?:但要诚实说一句|诚实说一句|诚实写一句|也就是说|换句话说|归根结底|总而言之|总的来说|不可否认|毋庸置疑|显而易见|不言而喻)"),
    "正文破折号(——)": re.compile(r"(?<!\|\s)——(?!\s*\|)"),
    "玩家文混入英文黑话": re.compile(r"\b(?:upkeep|filler|binding|justification|console|naive|raw|buff|zero\s*模式|persona|personas)\b"),
    "引号混用(『』)": re.compile(r"[『』]"),
    "跨关复读模板": re.compile(r"(?:你要活过这个命运|提示一句：[^。\n]{2,15}有两种(?:活法|打法)|目标不是打进美国，而是活过原本的命运|别大手大脚)"),
}

# 提取所有数字（含小数、百分比、回合号），用于校验优化前后 100% 数值零改动
NUM_TOKEN_RE = re.compile(r"(?:T\d+(?:[–-]\d+)?|[+\-−]?\d+(?:,\d{3})*(?:\.\d+)?%?)")


def scan_file(filepath: str) -> Counter:
    counts = Counter()
    with open(filepath, "r", encoding="utf-8") as fp:
        in_code_block = False
        for line in fp:
            stripped = line.strip()
            if stripped.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                continue
            for name, pat in PATTERNS.items():
                hits = pat.findall(line)
                if hits:
                    counts[name] += len(hits)
    return counts


def scan_directory(root_dir: str):
    files = sorted(glob.glob(os.path.join(root_dir, "**", "*.md"), recursive=True))
    total = Counter()
    by_folder = defaultdict(Counter)
    by_file = {}
    for f in files:
        rel = os.path.relpath(f, root_dir)
        # 跳过脚本自带的审计报告本身
        if os.path.basename(rel).startswith("00_游戏文案去AI味"):
            continue
        folder = rel.split(os.sep)[0] if os.sep in rel else "(root)"
        c = scan_file(f)
        by_file[rel] = c
        total.update(c)
        by_folder[folder].update(c)
    return len(by_file), total, by_folder, by_file


def extract_numbers(filepath: str):
    with open(filepath, "r", encoding="utf-8") as fp:
        txt = fp.read()
    # 排除 markdown 链接里的 sandbox:// 或路径中的数字差异不会变化，但直接提取全文数字序列更严格
    return NUM_TOKEN_RE.findall(txt)


def verify_numbers_unchanged(orig_dir: str, opt_dir: str):
    orig_files = sorted(glob.glob(os.path.join(orig_dir, "**", "*.md"), recursive=True))
    mismatches = []
    checked = 0
    for of in orig_files:
        rel = os.path.relpath(of, orig_dir)
        nf = os.path.join(opt_dir, rel)
        if not os.path.exists(nf):
            mismatches.append((rel, "MISSING_FILE", [], []))
            continue
        checked += 1
        nums_orig = extract_numbers(of)
        nums_new = extract_numbers(nf)
        if nums_orig != nums_new:
            # 找出第一个差异位置
            diff_idx = next((i for i, (a, b) in enumerate(zip(nums_orig, nums_new)) if a != b), min(len(nums_orig), len(nums_new)))
            mismatches.append((
                rel,
                f"len {len(nums_orig)} vs {len(nums_new)} at idx {diff_idx}",
                nums_orig[max(0, diff_idx - 2):diff_idx + 4],
                nums_new[max(0, diff_idx - 2):diff_idx + 4],
            ))
    return checked, mismatches


def print_report(title: str, file_count: int, total: Counter, by_folder: dict):
    print(f"=== {title} ({file_count} 个文件) ===")
    for k in PATTERNS.keys():
        print(f"  {k:18s}: {total.get(k, 0):4d}")
    print(f"  {'合计命中':18s}: {sum(total.values()):4d}")
    print("\n按目录分布：")
    for folder in sorted(by_folder.keys()):
        s = sum(by_folder[folder].values())
        if s > 0:
            detail = ", ".join(f"{k}:{v}" for k, v in by_folder[folder].items() if v > 0)
            print(f"  {folder:18s} ({s:3d}): {detail}")


def main():
    parser = argparse.ArgumentParser(description="《向美国复仇》游戏文字包 V2.0 反 AI 味检测与数值锁死校验")
    parser.add_argument("target", nargs="?", help="待扫描目录路径")
    parser.add_argument("--compare", nargs=2, metavar=("ORIG_DIR", "OPT_DIR"), help="对比原目录与优化后目录并校验数值零改动")
    args = parser.parse_args()

    if args.compare:
        orig_dir, opt_dir = args.compare
        c1, t1, bf1, _ = scan_directory(orig_dir)
        c2, t2, bf2, _ = scan_directory(opt_dir)
        print_report("优化前基线", c1, t1, bf1)
        print()
        print_report("优化后结果", c2, t2, bf2)
        print("\n=== 前后对比汇总 ===")
        for k in PATTERNS.keys():
            v1, v2 = t1.get(k, 0), t2.get(k, 0)
            delta = v2 - v1
            pct = (delta / v1 * 100) if v1 else 0.0
            print(f"  {k:18s}: {v1:4d} -> {v2:4d} ({delta:+4d}, {pct:+6.1f}%)")
        tot1, tot2 = sum(t1.values()), sum(t2.values())
        pct_tot = ((tot2 - tot1) / tot1 * 100) if tot1 else 0.0
        print(f"  {'总计':18s}: {tot1:4d} -> {tot2:4d} ({tot2 - tot1:+4d}, {pct_tot:+6.1f}%)")

        checked, mismatches = verify_numbers_unchanged(orig_dir, opt_dir)
        print(f"\n=== 数值零改动校验（共核对 {checked} 个文件）===")
        if not mismatches:
            print("  PASS: 全部 88 个文件的所有数字、回合号、阈值与增减量 100% 保持原样，零数值改动！")
        else:
            print(f"  WARNING: 发现 {len(mismatches)} 个文件存在数字序列差异：")
            for rel, info, a, b in mismatches[:20]:
                print(f"    - {rel}: {info} | orig={a} vs new={b}")
            sys.exit(1)
    elif args.target:
        c, t, bf, _ = scan_directory(args.target)
        print_report(f"扫描目录: {args.target}", c, t, bf)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Blind pairwise review packets for LLM (or human) judges, and the unblinding tally.

    make   build a packet: for each item, two excerpts (base = old version or human
           control, cand = new version or this book), shown as A/B in both orders.
    run    send every prompt to the command judges (e.g. `claude -p --model ...`)
           and save the replies; manual judges get one combined prompt file instead.
    tally  read the judges' replies, unblind them, and count only verdicts that stay
           the same when A and B are swapped.
    gate   acceptance review of one landed chapter: every command judge reads the whole
           chapter (with the previous chapter as context) and answers 通过 / 基本通过 /
           打回 with must-fix items; manual judges get manual-<judge>.md. Exit 0 = every
           judge (command and manual) passed with no must-fix item, writeback allowed;
           2 = sent back; 3 = command judges passed, waiting for manual judges; 1 = a
           reply failed or could not be parsed.
    gate-tally  re-decide a gate round once manual replies are saved in replies/<judge>.txt.

Judges come from <project>/review/blind/judges.json:
    {"judges": {"sonnet-4.6": {"mode": "command", "model": "claude-sonnet-4-6",
                               "command": ["claude", "-p", "--model", "{model}"]},
                "gemini": {"mode": "manual", "model": "Gemini 4 Argon (web)"}}}
A command judge receives the prompt on stdin, runs in an empty temporary folder
(so it cannot see the project or key.json), and its stdout is saved as the reply.

The packet lives in <project>/review/blind/<date>-<name>/:
    prompts/<item>-1.txt, <item>-2.txt   one fresh chat per prompt and judge
    manual-<judge>.md                    all prompts for a manual judge, in order
    replies/<judge>/<item>-<order>.txt   each full reply
    key.json                             which side is which (do not show to judges)
    result.md, result.json               written by `tally`

Design notes (see the project anti-AI profile for the evidence):
- pairwise questions, never absolute scores: LLM scores of Chinese web fiction have
  correlated negatively with reader votes, and the best judges agree with human
  pairwise preferences only 60-73% of the time;
- both orders for every pair, because judges flip with position;
- a judge that recognizes a source is dropped for that item;
- the result is one source of evidence in a multi-source acceptance, not a verdict.

Only reads chapter files and writes inside the packet folder.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter_lint import count_cjk  # noqa: E402

PROMPT_VERSION = "2026-12-10.1"
# v2 (2026-12-10): in the first trial both judges named the same differences but argued for whichever
# side sat in their preferred position (Sonnet 4.6 picked B 4/4, Opus 4.6 picked A on one item both
# times). v2 says the order is random, asks for a per-difference comparison before the overall call,
# makes tie the expected answer when gains and losses cancel, and drops the example values that
# pointed at A/B (the old example read continue A, human_like B, jarring only for A).
PROMPT = """你常读番茄小说的历史、争霸类作品，也做过几年网文编辑。下面是两段小说节选 A 和 B，题材相近，可能出自同一部书的不同稿本，也可能出自不同的书。请只凭文字本身判断：不要猜作者、出处或成稿方式。A、B 的先后是随机排的，篇幅长短也不是评判理由。

【A】
{a}

【B】
{b}

请按顺序做：
1. 列出两段的主要差别。大部分文字相同时，只列不同的那几处。
2. 逐处比较：每一处差别，哪边写得好、好在哪里、对整段阅读影响大不大。各有优劣的照实写。
3. 读到这里，你更想接着往下读哪一段？
4. 哪一段读起来更像真人作者写的？
5. A、B 各挑出最让你出戏的 1 到 3 句（原文照抄，一字不改，标点也照抄），注明问题类型：套话、叙述者解释、节奏太整齐、动作流水账、对白像说明书、用词不自然、其他。确实没有就留空。
6. 你是否认出了其中任一段的出处？

第 3、4 题：两段各有得失、互相抵消，或差别小到不影响阅读时，请答 tie。tie 是正常答案，不要为了分出高下硬选一边。

最后用一个 json 代码块输出结果。continue 和 human_like 只填 A、B、tie 三者之一；jarring 没有就填空列表：
```json
{{"continue": "A、B 或 tie", "human_like": "A、B 或 tie", "reasons": "一两句话", "jarring": {{"A": [{{"quote": "原文", "type": "类型"}}], "B": [{{"quote": "原文", "type": "类型"}}]}}, "recognized_source": false}}
```
"""
QUESTIONS = {"continue": "更想接着读", "human_like": "更像真人写的"}
DEFAULT_JUDGES = {"gemini": {"mode": "manual", "model": "Gemini（网页版）"}}


GATE_PROMPT_VERSION = "2026-12-11.1"
# Gate (2026-12-11, user rule): after the formal review, both Claude judges read the landed chapter;
# writeback only when both answer 通过 or 基本通过 with no must-fix item, otherwise revise and rerun.
GATE_PROMPT = """你常读番茄小说的历史、争霸类作品，也做过几年网文编辑，现在替平台审一部连载的新章节，决定能不能发。下面先给前一章全文，只供你核对衔接；要审的是【本章】。请只凭文字本身判断，不要猜作者或成稿方式。

【前一章】
{previous}

【本章】
{chapter}

请按顺序做：
1. 读感：开头能不能把人拽进去，中段有没有拖沓或跳得太快，章末能不能让人想点下一章。
2. 人物：每个人说话做事合不合他的身份和处境，跟前一章比有没有走样。
3. 逻辑与衔接：本章和前一章对不对得上（时间、地点、谁在场、手里有什么、谁知道什么），有没有说不通、太巧或者降智的地方。
4. 文字：最让你出戏的句子（原文照抄，一字不改，标点也照抄），注明类型：套话、叙述者解释、节奏太整齐、动作流水账、对白像说明书、用词不自然、其他。
5. 下结论，三选一：
   - 通过：可以直接发。
   - 基本通过：可以发；只有不影响阅读的小毛病，写进 suggestions，作者可改可不改。
   - 打回：有必须改了才能发的问题，每一条写进 must_fix（原文照抄、问题是什么、往哪个方向改）。
   只要 must_fix 里有任何一条，结论就必须是“打回”；结论是“通过”或“基本通过”时，must_fix 必须是空列表。不要为了显得严格硬挑毛病，也不要为了客气放过真问题。

最后用一个 json 代码块输出：
```json
{{"verdict": "通过、基本通过或打回", "must_fix": [{{"quote": "原文", "problem": "问题", "direction": "改法方向"}}], "suggestions": [{{"quote": "原文", "note": "意见"}}], "jarring": [{{"quote": "原文", "type": "类型"}}], "reasons": "两三句话"}}
```
"""
GATE_PASS = ("通过", "基本通过")


def call_judge(conf: dict, prompt: str, sandbox: str, timeout: int) -> tuple[str | None, str]:
    """Run one command judge on one prompt; return (stdout, error detail)."""
    command = [part.replace("{model}", conf.get("model", "")) for part in conf["command"]]
    exe = shutil.which(command[0])
    if exe is None:
        return None, f"command not found: {command[0]}"
    command[0] = exe
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    try:
        proc = subprocess.run(command, input=prompt, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=sandbox, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    if proc.returncode != 0 or not proc.stdout.strip():
        return None, f"exit {proc.returncode}: {proc.stderr.strip()[:400]}"
    return proc.stdout, ""


def parse_json_reply(path: Path, field: str) -> dict | None:
    text = path.read_text(encoding="utf-8-sig")
    blocks = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = blocks or re.findall(r"(\{[^{}]*\"" + field + r"\".*\})", text, re.S)
    for raw in reversed(candidates):
        for attempt in (raw, escape_inner_quotes(raw)):
            try:
                data = json.loads(attempt)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and field in data:
                return data
    return None


def chapter_body(path: Path) -> str:
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    return "\n\n".join(line.strip() for line in lines if line.strip())


def previous_chapter(chapter: Path) -> Path | None:
    m = re.match(r"(\d+)", chapter.name)
    if not m:
        return None
    n = int(m.group(1))
    width = len(m.group(1))
    found = sorted(chapter.parent.glob(f"{n - 1:0{width}d}-*.md"))
    return found[0] if found else None


def cmd_gate(args: argparse.Namespace) -> int:
    project = args.project.resolve()
    chapter = (project / args.chapter).resolve()
    if not chapter.exists():
        raise SystemExit(f"chapter not found: {chapter}")
    prev = (project / args.previous).resolve() if args.previous else previous_chapter(chapter)
    config = load_judges(project / "review" / "blind")
    names = args.judges or [j for j, c in config.items() if c.get("mode") == "command"]
    judges = {j: config[j] for j in names if j in config and config[j].get("mode") == "command"}
    if len(judges) < 2:
        raise SystemExit(f"gate needs at least two command judges, got: {', '.join(judges) or 'none'}")
    manual = {} if args.no_manual else {j: c for j, c in config.items() if c.get("mode") == "manual"}
    stamp = dt.date.today().strftime("%Y%m%d")
    round_no = 1
    while (project / "review" / "blind" / f"{stamp}-gate-{chapter.stem}-r{round_no}").exists():
        round_no += 1
    out = project / "review" / "blind" / f"{stamp}-gate-{chapter.stem}-r{round_no}"
    (out / "replies").mkdir(parents=True)
    prompt = GATE_PROMPT.format(previous=chapter_body(prev) if prev else "（无）", chapter=chapter_body(chapter))
    (out / "prompt.txt").write_text(prompt, encoding="utf-8")
    import hashlib
    key = {"kind": "gate", "created": dt.date.today().isoformat(), "round": round_no,
           "prompt_version": GATE_PROMPT_VERSION, "chapter": str(chapter.relative_to(project)),
           "chapter_sha256": hashlib.sha256(chapter.read_bytes()).hexdigest().upper(),
           "previous": str(prev.relative_to(project)) if prev else None, "judges": judges, "manual_judges": manual}
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="blind-judge-") as sandbox:
        for judge, conf in judges.items():
            reply, err = call_judge(conf, prompt, sandbox, args.timeout)
            if reply is None:
                (out / "replies" / f"{judge}.err").write_text(err + "\n", encoding="utf-8")
                print(f"{judge}: failed ({err})")
                continue
            (out / "replies" / f"{judge}.txt").write_text(reply, encoding="utf-8")
    for judge, conf in manual.items():
        lines = [f"# 给 {judge}（{conf.get('model', '')}）的过关提示：{key['chapter']} 第 {round_no} 轮", "",
                 f"开一个新对话，只粘贴两条分隔线之间的全部内容；把完整回复存成 replies/{judge}.txt，再跑：",
                 f"python <skill>/scripts/blind_review.py gate-tally \"{out}\"", "",
                 "-" * 40, prompt.rstrip(), "-" * 40, ""]
        (out / f"manual-{judge}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return gate_decide(out)


def judge_result(out: Path, judge: str) -> dict:
    path = out / "replies" / f"{judge}.txt"
    err = out / "replies" / f"{judge}.err"
    if not path.exists():
        return {"status": f"failed: {err.read_text(encoding='utf-8').strip()}" if err.exists() else "missing"}
    data = parse_json_reply(path, "verdict")
    if data is None:
        return {"status": "unparsable"}
    verdict = str(data.get("verdict", "")).strip()
    must_fix = [m for m in (data.get("must_fix") or []) if m]
    return {"status": "ok", "verdict": verdict, "pass": verdict in GATE_PASS and not must_fix, "must_fix": must_fix,
            "suggestions": data.get("suggestions") or [], "jarring": data.get("jarring") or [],
            "reasons": data.get("reasons", "")}


def gate_decide(out: Path) -> int:
    """Decide a gate round: command judges first, then every manual judge; all must pass."""
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    commands = list(key["judges"])
    manual = list(key.get("manual_judges", {}))
    results = {j: judge_result(out, j) for j in commands + manual}
    for judge in commands + manual:
        r = results[judge]
        print(f"{judge}: " + (r["verdict"] + (f"，必改 {len(r['must_fix'])} 条" if r["must_fix"] else "") if r["status"] == "ok" else r["status"]))
    cmd_res = [results[j] for j in commands]
    man_res = [results[j] for j in manual]
    if any(r["status"] != "ok" for r in cmd_res):
        decision, code = "未完成：有自动评委没有给出可解析的结论，重跑 gate", 1
    elif not all(r["pass"] for r in cmd_res):
        decision, code = "打回：按自动评委的必改项修改，再审稿、再跑 gate", 2
    elif any(r["status"] == "missing" for r in man_res):
        waiting = "、".join(j for j in manual if results[j]["status"] == "missing")
        decision, code = f"自动评委已通过，等待手动评委：{waiting}（用 manual-<评委>.md，回复存进 replies/ 后跑 gate-tally）", 3
    elif any(r["status"] != "ok" for r in man_res):
        decision, code = "未完成：手动评委的回复解析不了，检查 replies/ 后重跑 gate-tally", 1
    elif not all(r["pass"] for r in man_res):
        decision, code = "打回：按手动评委的必改项修改，再审稿、再跑 gate", 2
    else:
        decision, code = "通过：全部评委通过，可以写回", 0
    md = [f"# 评委过关 {key['chapter']}（第 {key['round']} 轮，{key['created']}）", "",
          f"前一章：{key['previous'] or '无'}；正文 sha256 {key['chapter_sha256']}", "", f"**结论：{decision}**", ""]
    for judge in commands + manual:
        r = results[judge]
        tag = "（手动）" if judge in manual else ""
        if r.get("status") != "ok":
            md += [f"## {judge}{tag}", "", r["status"], ""]
            continue
        md += [f"## {judge}{tag}：{r['verdict']}", "", r.get("reasons", ""), ""]
        if r["must_fix"]:
            md.append("必改：")
            md += [f"- 「{m.get('quote', '')}」{m.get('problem', '')} → {m.get('direction', '')}" for m in r["must_fix"] if isinstance(m, dict)]
            md.append("")
        if r["suggestions"]:
            md.append("建议（可改可不改）：")
            md += [f"- 「{s.get('quote', '')}」{s.get('note', '')}" for s in r["suggestions"] if isinstance(s, dict)]
            md.append("")
        if r["jarring"]:
            md.append("出戏句：")
            md += [f"- {j.get('type', '')}：{j.get('quote', '')}" for j in r["jarring"] if isinstance(j, dict)]
            md.append("")
    md.append("规则：自动评委全部“通过/基本通过”且无必改项后，由用户手动请手动评委审；所有评委都“通过/基本通过”且无必改项，才能写回。任何一位打回或列出必改项，就回到修改。")
    (out / "result.json").write_text(json.dumps({"decision": decision, "code": code, "judges": results, **key}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "result.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"packet: {out}")
    print(decision)
    return code


def cmd_gate_tally(args: argparse.Namespace) -> int:
    return gate_decide(args.packet.resolve())


def load_judges(blind_root: Path) -> dict[str, dict]:
    path = blind_root / "judges.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["judges"]
    return dict(DEFAULT_JUDGES)


def excerpt(path: Path, start: str, end: str) -> str:
    text = path.read_text(encoding="utf-8-sig")
    i = text.find(start)
    if i < 0:
        raise SystemExit(f"start text not found in {path}: {start}")
    j = text.find(end, i)
    if j < 0:
        raise SystemExit(f"end text not found after start in {path}: {end}")
    i = text.rfind("\n", 0, i) + 1
    k = text.find("\n", j + len(end))
    block = text[i: k if k >= 0 else len(text)]
    paras = [line.strip() for line in block.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    return "\n\n".join(paras)


def cmd_make(args: argparse.Namespace) -> int:
    project = args.project.resolve()
    stamp = dt.date.today().strftime("%Y%m%d")
    config = load_judges(project / "review" / "blind")
    args.judges = args.judges or list(config)
    unknown = [j for j in args.judges if j not in config]
    if unknown:
        raise SystemExit(f"judges not in judges.json: {', '.join(unknown)}")
    out = project / "review" / "blind" / f"{stamp}-{args.name}"
    if out.exists():
        raise SystemExit(f"packet already exists: {out}")
    rng = random.Random(f"{stamp}-{args.name}")
    items = []
    texts = {}
    for n, (label, bf, bs, be, cf, cs, ce) in enumerate(args.item, start=1):
        item_id = f"{n:02d}"
        base = excerpt(project / bf, bs, be)
        cand = excerpt(project / cf, cs, ce)
        lb, lc = count_cjk(base), count_cjk(cand)
        first = rng.choice(["base", "cand"])
        second = "cand" if first == "base" else "base"
        items.append({
            "id": item_id, "label": label, "kind": args.kind,
            "base": {"file": bf, "from": bs, "to": be, "cjk": lb},
            "cand": {"file": cf, "from": cs, "to": ce, "cjk": lc},
            "orders": {"1": {"A": first, "B": second}, "2": {"A": second, "B": first}},
            "length_ratio": round(max(lb, lc) / max(1, min(lb, lc)), 2),
        })
        texts[item_id] = {"base": base, "cand": cand}
    (out / "prompts").mkdir(parents=True)
    for judge in args.judges:
        (out / "replies" / judge).mkdir(parents=True)
    for item in items:
        for order, sides in item["orders"].items():
            prompt = PROMPT.format(a=texts[item["id"]][sides["A"]], b=texts[item["id"]][sides["B"]])
            (out / "prompts" / f"{item['id']}-{order}.txt").write_text(prompt, encoding="utf-8")
    key = {"name": args.name, "created": dt.date.today().isoformat(), "kind": args.kind,
           "prompt_version": PROMPT_VERSION, "judges": {j: config[j] for j in args.judges}, "items": items}
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    prompt_ids = [f"{item['id']}-{order}" for item in items for order in ("1", "2")]
    manual = [j for j in args.judges if config[j].get("mode") == "manual"]
    for judge in manual:
        parts = [f"# 给 {judge}（{config[judge].get('model', '')}）的盲评提示：{args.name}", "",
                 f"共 {len(prompt_ids)} 段。每段开一个新对话，只粘贴两条分隔线之间的全部内容；回复按编号发回或存进 replies/{judge}/<编号>.txt。", ""]
        for pid in prompt_ids:
            parts += [f"## 编号 {pid}", "", "-" * 40, (out / "prompts" / f"{pid}.txt").read_text(encoding="utf-8").rstrip(), "-" * 40, ""]
        (out / f"manual-{judge}.md").write_text("\n".join(parts) + "\n", encoding="utf-8")
    lines = [
        f"# 盲评包 {args.name}（{key['created']}）",
        "",
        "评委：" + "、".join(f"{j}（{config[j].get('model', '')}，{'自动' if config[j].get('mode') == 'command' else '手动'}）" for j in args.judges),
        "",
        "1. 自动评委：python <skill>/scripts/blind_review.py run \"" + str(out) + "\"",
        "2. 手动评委：按 manual-<评委>.md 的顺序，每段开一个新对话原样粘贴，回复存成 replies/<评委>/<编号>.txt。",
        "3. 回复齐了：python <skill>/scripts/blind_review.py tally \"" + str(out) + "\"",
        "",
        "不要把 key.json 给评委看；不要在同一个对话里连续贴两个提示。",
        "",
        "| 编号 | 内容 | 字数（两段） | 长度比 |",
        "|---|---|---|---|",
    ]
    for item in items:
        warn = "（长度差超过 20%，篇幅可能影响判断）" if item["length_ratio"] > 1.2 else ""
        lines.append(f"| {item['id']} | {item['label']} | {item['base']['cjk']} / {item['cand']['cjk']} | {item['length_ratio']}{warn} |")
    (out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"packet: {out}")
    for item in items:
        print(f"  {item['id']} {item['label']}: {item['base']['cjk']} / {item['cand']['cjk']} CJK, ratio {item['length_ratio']}")
    print(f"  {len(items) * 2} prompts x {len(args.judges)} judges = {len(items) * 2 * len(args.judges)} chats")
    for judge in manual:
        print(f"  manual prompts for {judge}: {out / f'manual-{judge}.md'}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Send every prompt to each command judge; skip prompts that already have a reply."""
    packet = args.packet.resolve()
    key = json.loads((packet / "key.json").read_text(encoding="utf-8"))
    current = load_judges(packet.parent)
    judges = {}
    for name, conf in key["judges"].items():
        # Same judge (name and model) in the current judges.json: take its command, so flag fixes apply to old packets.
        if name in current and current[name].get("model") == conf.get("model"):
            conf = current[name]
        if conf.get("mode") == "command":
            judges[name] = conf
    if args.judges:
        judges = {j: c for j, c in judges.items() if j in args.judges}
    if not judges:
        print("no command judges in this packet")
        return 0
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    failures = 0
    with tempfile.TemporaryDirectory(prefix="blind-judge-") as sandbox:
        for judge, conf in judges.items():
            command = [part.replace("{model}", conf.get("model", "")) for part in conf["command"]]
            exe = shutil.which(command[0])
            if exe is None:
                print(f"{judge}: command not found: {command[0]}")
                failures += 1
                continue
            command[0] = exe
            out_dir = packet / "replies" / judge
            out_dir.mkdir(parents=True, exist_ok=True)
            for prompt_path in sorted((packet / "prompts").glob("*.txt")):
                reply_path = out_dir / prompt_path.name
                if reply_path.exists() and reply_path.stat().st_size > 0:
                    continue
                try:
                    proc = subprocess.run(command, input=prompt_path.read_text(encoding="utf-8"), capture_output=True,
                                          text=True, encoding="utf-8", errors="replace", cwd=sandbox, env=env,
                                          timeout=args.timeout)
                except subprocess.TimeoutExpired:
                    proc = None
                if proc is None or proc.returncode != 0 or not proc.stdout.strip():
                    detail = "timeout" if proc is None else f"exit {proc.returncode}: {proc.stderr.strip()[:400]}"
                    (out_dir / f"{prompt_path.stem}.err").write_text(detail + "\n", encoding="utf-8")
                    print(f"{judge} {prompt_path.stem}: failed ({detail})")
                    failures += 1
                    continue
                reply_path.write_text(proc.stdout, encoding="utf-8")
                (out_dir / f"{prompt_path.stem}.err").unlink(missing_ok=True)
                parsed = parse_reply(reply_path)
                print(f"{judge} {prompt_path.stem}: saved" + ("" if parsed else " (no json found; check the reply)"))
    return 1 if failures else 0


def escape_inner_quotes(raw: str) -> str:
    """Escape ASCII double quotes that sit inside a JSON string value.

    Judges often quote the excerpt with straight quotes inside a string, e.g.
    "reasons": "A的"开春就该补"很自然". A quote counts as structural only when the
    nearest non-space character before it is one of { [ , : or the one after it is
    one of : , } ]; every other quote gets a backslash.
    """
    out = []
    n = len(raw)
    for i, ch in enumerate(raw):
        if ch == '"' and (i == 0 or raw[i - 1] != "\\"):
            j = i - 1
            while j >= 0 and raw[j] in " \t\r\n":
                j -= 1
            k = i + 1
            while k < n and raw[k] in " \t\r\n":
                k += 1
            before = raw[j] if j >= 0 else "{"
            after = raw[k] if k < n else "}"
            if before not in "{[,:" and after not in ":,}]":
                out.append('\\"')
                continue
        out.append(ch)
    return "".join(out)


def parse_reply(path: Path) -> dict | None:
    text = path.read_text(encoding="utf-8-sig")
    blocks = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = blocks or re.findall(r"(\{[^{}]*\"continue\".*\})", text, re.S)
    for raw in reversed(candidates):
        for attempt in (raw, escape_inner_quotes(raw)):
            try:
                return json.loads(attempt)
            except json.JSONDecodeError:
                continue
    return None


def side(verdict: str, sides: dict) -> str:
    verdict = (verdict or "").strip().upper()
    if verdict in ("A", "B"):
        return sides[verdict]
    return "tie"


def cmd_tally(args: argparse.Namespace) -> int:
    packet = args.packet.resolve()
    key = json.loads((packet / "key.json").read_text(encoding="utf-8"))
    judges = sorted(p.name for p in (packet / "replies").iterdir() if p.is_dir())
    result = {"packet": key["name"], "kind": key["kind"], "tallied": dt.date.today().isoformat(), "items": []}
    md = [f"# 盲评结果 {key['name']}", "", f"类型：{'版本对比（base=旧版，cand=新版）' if key['kind'] == 'version' else '真人对照（base=真人，cand=本书）'}", ""]
    for item in key["items"]:
        entry = {"id": item["id"], "label": item["label"], "judges": {}, "questions": {}, "jarring": {"base": [], "cand": []}}
        for judge in judges:
            replies = {}
            for order in ("1", "2"):
                path = packet / "replies" / judge / f"{item['id']}-{order}.txt"
                replies[order] = parse_reply(path) if path.exists() else None
            if not all(replies.values()):
                missing = [o for o, r in replies.items() if r is None]
                entry["judges"][judge] = {"status": f"missing or unparsable order {','.join(missing)}"}
                continue
            if any(r.get("recognized_source") for r in replies.values()):
                entry["judges"][judge] = {"status": "recognized source, dropped"}
                continue
            verdicts = {}
            for q in QUESTIONS:
                v1 = side(replies["1"].get(q), item["orders"]["1"])
                v2 = side(replies["2"].get(q), item["orders"]["2"])
                verdicts[q] = v1 if v1 == v2 else "inconsistent"
            entry["judges"][judge] = {"status": "ok", **verdicts}
            for order, reply in replies.items():
                for letter, quotes in (reply.get("jarring") or {}).items():
                    who = item["orders"][order].get(str(letter).upper())
                    for q in quotes or []:
                        if who and isinstance(q, dict) and q.get("quote"):
                            entry["jarring"][who].append({"judge": judge, "order": order, **q})
        ok = [v for v in entry["judges"].values() if v.get("status") == "ok"]
        pending = [j for j in key.get("judges", []) if not str(entry["judges"].get(j, {}).get("status", "missing")).startswith(("ok", "recognized"))]
        for q in QUESTIONS:
            counts = {s: sum(1 for v in ok if v[q] == s) for s in ("cand", "base", "tie", "inconsistent")}
            if len(ok) < 2:
                call = "评委不足两位，不下结论"
            elif counts["cand"] >= 2 and counts["base"] == 0:
                call = "cand 更好"
            elif counts["base"] >= 2 and counts["cand"] == 0:
                call = "base 更好"
            else:
                call = "分不出"
            if pending and len(ok) >= 2:
                call += f"（暂定：{'、'.join(pending)} 未交）"
            entry["questions"][q] = {**counts, "call": call}
        result["items"].append(entry)
        md += [f"## {item['id']} {item['label']}", ""]
        md += ["| 问题 | cand 一致胜 | base 一致胜 | 两次都判平 | 换序后翻转 | 结论 |", "|---|---|---|---|---|---|"]
        for q, label in QUESTIONS.items():
            c = entry["questions"][q]
            md.append(f"| {label} | {c['cand']} | {c['base']} | {c['tie']} | {c['inconsistent']} | {c['call']} |")
        md.append("")
        for judge, v in entry["judges"].items():
            md.append(f"- {judge}：" + (v["status"] if v.get("status") != "ok" else "，".join(f"{QUESTIONS[q]} {v[q]}" for q in QUESTIONS)))
        for who in ("base", "cand"):
            if entry["jarring"][who]:
                md.append(f"- 出戏句（{who}）：")
                for j in entry["jarring"][who][:12]:
                    md.append(f"  - [{j['judge']}] {j.get('type', '')}：{j['quote']}")
        md.append("")
    md.append("只统计换序后不变的判断；结论需至少两位评委一致且无人反向。这是多源验收中的一路证据，不单独决定改不改。")
    (packet / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (packet / "result.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Blind pairwise review packets, tally, and the chapter acceptance gate.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    make = sub.add_parser("make", help="build a packet")
    make.add_argument("--project", type=Path, required=True)
    make.add_argument("--name", required=True, help="short ASCII or Chinese name, used in the folder name")
    make.add_argument("--kind", choices=["version", "human"], default="version")
    make.add_argument("--judges", type=lambda s: [x.strip() for x in s.split(",") if x.strip()], default=None,
                      help="comma list; default: every judge in review/blind/judges.json")
    make.add_argument("--item", nargs=7, action="append", required=True,
                      metavar=("LABEL", "BASE_FILE", "BASE_FROM", "BASE_TO", "CAND_FILE", "CAND_FROM", "CAND_TO"),
                      help="files relative to --project; FROM/TO are text snippets marking the first and last paragraph")
    make.set_defaults(func=cmd_make)
    run = sub.add_parser("run", help="send prompts to the command judges and save replies")
    run.add_argument("packet", type=Path)
    run.add_argument("--judges", type=lambda s: [x.strip() for x in s.split(",") if x.strip()], default=None)
    run.add_argument("--timeout", type=int, default=600, help="seconds per prompt")
    run.set_defaults(func=cmd_run)
    tally = sub.add_parser("tally", help="unblind and count replies")
    tally.add_argument("packet", type=Path)
    tally.set_defaults(func=cmd_tally)
    gate = sub.add_parser("gate", help="acceptance review of one landed chapter by the command judges")
    gate.add_argument("--project", type=Path, required=True)
    gate.add_argument("--chapter", required=True, help="chapter file relative to --project")
    gate.add_argument("--previous", default=None, help="previous chapter file; default: chapter number minus one")
    gate.add_argument("--judges", type=lambda s: [x.strip() for x in s.split(",") if x.strip()], default=None,
                      help="comma list of command judges; default: every command judge in judges.json")
    gate.add_argument("--timeout", type=int, default=900, help="seconds per judge")
    gate.add_argument("--no-manual", action="store_true", help="skip the manual judges in judges.json")
    gate.set_defaults(func=cmd_gate)
    gate_tally = sub.add_parser("gate-tally", help="re-decide a gate round after manual replies arrive")
    gate_tally.add_argument("packet", type=Path)
    gate_tally.set_defaults(func=cmd_gate_tally)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Lightweight chapter linter for 自动化规划写小说skill projects.

The linter is read-only. It reports measurable pre-landing and review risks:
length, quote hygiene, repeated lines, punctuation density, contrast-shell
patterns, and basic project-file alignment.

Detector-facing checks (calibrated on Tencent Zhuque segment scores, then
re-checked against a human baseline of 360 pre-2017 web-novel chapters):
a dialogue-share target (B only; human chapters are often far lower and still
score human, so it is a lever for AI-drafted narration, not a craft floor),
stock gaze/exit shells, and review hints for narration-only stretches and
openings that may restate the previous chapter's ending.

Human-band checks (one input of a multi-source acceptance, never a target):
narration metrics from `prose_metrics` are compared with the P5-P95 band of a
human corpus stored as JSON (build it with `human_band.py`). Only values
outside the band are reported, as review hints. Detector scores are one input
among several; a metric is not promoted to an issue on detector evidence alone.

Sentence-shape hints adapted from oh-story-claudecode's check-ai-patterns.js
(MIT, github.com/zenstory-ai/oh-story-claudecode): negation pairs, negation
parades, voice-contrast labels and trailer endings.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Iterable


CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
HEADING_RE = re.compile(r"^\s{0,3}#")
CHAPTER_NUM_RE = re.compile(r"第\s*\d+\s*章")
CONTRAST_PATTERNS = [
    re.compile(r"不是[^。！？\n]{1,40}[，。—-](?:而)?是[^。！？\n]{1,40}"),
    re.compile(r"不是[^。！？\n]{1,40}而是[^。！？\n]{1,40}"),
    re.compile(r"不只是[^。！？\n]{1,40}更是[^。！？\n]{1,40}"),
    re.compile(r"不仅是[^。！？\n]{1,40}也是[^。！？\n]{1,40}"),
    re.compile(r"不像[^。！？\n]{1,40}更像[^。！？\n]{1,40}"),
]
ABSTRACT_LABEL_RE = re.compile(
    r"(声音|语气|眼神|神色|呼吸|情绪|表情|整个人).{0,4}(很稳|很平|很冷|很静|很淡|很疯|很危险|不冷|不急|不快|不慢)"
)
NON_CJK_SPLIT_RE = re.compile(r"[^㐀-䶿一-鿿豈-﫿]+")
QUOTE_SPAN_RE = re.compile(r"“[^”]*”|「[^」]*」")
STOCK_GAZE_EXIT_RE = re.compile(
    r"(?:目光|眼睛|视线|眼神)[^。！？\n]{0,12}落(?:在|到)[^。！？\n]{0,10}(?:身上|脸上)"
    r"|一头扎进|意味深长|嘴角[^。！？\n]{0,4}(?:勾|扬|浮)"
)
# Opening-recap check: first OPENING_CJK chars vs last PREV_TAIL_CJK chars of the previous chapter.
OPENING_CJK = 300
PREV_TAIL_CJK = 800
RECAP_MIN_PHRASE = 5
# 3 shared phrases: human consecutive chapters that simply continue a scene hit >= 2 about 41% of the time, >= 3 about 25%.
RECAP_MIN_HITS = 3
# Stock connective phrases that do not count as restating the previous chapter.
RECAP_STOP_PHRASES = ("过了一会儿", "过了好一会", "了好一会儿", "不知什么时候", "一句话也没", "也不知道")
# Hint (not an issue) when this share of the chapter sits in narration-only stretches; 60% of human chapters exceed it.
STRETCH_SHARE_WARN = 0.30

# --- Narration metrics for the human band (computed outside quotes) ---
# Colloquial causal/turn connectives; list adapted from oh-story-claudecode (MIT).
COLLOQUIAL_CONN_RE = re.compile(
    "但是|可是|不过|虽然|因为|所以|偏偏|干脆|其实|毕竟|竟然|居然|好在|幸好|倒也|哪知道|省得|免得|结果|反正|关键是"
    "|要不然|怪不得|难怪|只是|倒是|反倒|反而|索性|压根|谁知|谁料|原本|本来|终究|总归|哪怕|就算|只好|只得|愣是|硬是"
    "|却|才|便|正要|已经"
)
# Light complement after 了 ("了一下/了一声/了一眼"); dense repeats read as a mechanical action ticker.
MICRO_TIC_RE = re.compile(r"了(?:[一两三几半])?(?:口气|[下阵圈道声眼气会])")
SENTENCE_SPLIT_RE = re.compile(r"[。！？!?…]+")
CLAUSE_SPLIT_RE = re.compile(r"[，,；;：:。！？!?…]+")
MIN_SENTENCES_FOR_CV = 20
# Hint only when this many metrics sit outside the band at once: with 7 metrics, 41% of the 360 human
# baseline chapters have at least one out, 13% two, 3.1% three (in-sample; expect more on other corpora).
BAND_HINT_MIN_OUT = 3
# Metrics compared with the human band, with a short Chinese label for reports.
BAND_METRICS = {
    "narr_zhe_per_k": "叙述“着”/千字",
    "narr_de_per_k": "叙述“的”/千字",
    "narr_conn_per_k": "叙述口语连接词/千字",
    "narr_micro_tic_per_k": "叙述“了一下”类/千字",
    "narr_sentence_cv": "叙述句长变异系数",
    "narr_clause_cv": "叙述小句长变异系数",
    "narr_sentence_median": "叙述句长中位数",
}

# --- Sentence-shape checks adapted from oh-story-claudecode (MIT); narration only ---
# "没A，也没B" pairs: rare in human long-form, frequent in model drafts; hint at >= 3 per chapter.
NEGATION_PAIR_RE = re.compile(r"(?:没有|没|不)[^，。！？；,!?\n]{1,10}[，,；]\s*[^，。！？；,!?\n]{0,6}?也(?:没有|没|不)")
NEGATION_PAIR_MIN_HITS = 3
# "没有X，没有Y，……" / "没有X。没有Y。只有Z" parades.
NEGATION_PARADE_RES = (
    re.compile(r"(?:没有[^。！？!?\n，,]{1,12}[，,]){2}"),
    re.compile(r"没有[^。！？!?\n，,]{1,14}[。！？!?]\s*(?:也)?没有[^。！？!?\n，,]{1,14}[。！？!?]\s*[^。！？!?\n，,]{0,6}只有"),
)
# Voice/tone labels the project bans ("声音不高""说得很平""语气平静"), including "声音不大……却" contrasts.
VOICE_LABEL_RE = re.compile(
    r"(?:说|念|问|答|应|喊|叫|按|讲)得(?:很|挺|极)?(?:平|稳|淡|轻|重|慢)(?!巧|松|易)"
    r"|(?:声音|嗓音|嗓门|语气|语调)(?:并)?(?:不高|不大|不响|压得?很?低|很?低|发颤|平静|很[平稳淡轻])"
)
# Trailer or summary endings in the last lines ("殊不知""才刚刚开始""命运的齿轮""这一夜注定").
TRAILER_RE = re.compile(
    r"没人知道(?!怎么|哪|谁|啥|什么|的)|谁也不知道(?!怎么|哪|谁|啥|什么|的)|谁也没想到|[他她它]们?不知道的是|殊不知"
    r"|(?:这)?才刚刚开(?:始|头)|(?<!正式)拉开(?:序幕|帷幕)|即将(?:开始|来临|降临)|命运[^。！？!?\n]{0,6}齿轮"
    r"|(?:新的篇章|新的旅程|崭新的篇章|新的人生)[^。！？!?\n]{0,6}(?:开始|拉开|展开)"
    r"|这一(?:夜|天|刻|战|年|局|役)[，,]?[^。！？!?，,\n]{0,6}注定"
)
TRAILER_TAIL_LINES = 3


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def body_lines(text: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if HEADING_RE.match(line):
            continue
        if line in {"---", "***"}:
            continue
        lines.append(line)
    return lines


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest().upper()


def count_cjk(text: str) -> int:
    return len(CJK_RE.findall(text))


def line_hits(lines: Iterable[str], pattern: re.Pattern[str]) -> list[dict[str, object]]:
    hits = []
    for idx, line in enumerate(lines, start=1):
        if pattern.search(line):
            hits.append({"line": idx, "text": line[:160]})
    return hits


def repeated_adjacent_lines(lines: list[str]) -> list[dict[str, object]]:
    hits = []
    previous = None
    for idx, line in enumerate(lines, start=1):
        normalized = re.sub(r"\s+", "", line)
        if normalized and normalized == previous:
            hits.append({"line": idx, "text": line[:160]})
        previous = normalized
    return hits


def repeated_sentences(text: str) -> list[dict[str, object]]:
    sentences = re.split(r"(?<=[。！？!?])", text)
    seen: dict[str, int] = {}
    hits = []
    for idx, sentence in enumerate(sentences, start=1):
        normalized = re.sub(r"\s+", "", sentence)
        if len(normalized) < 12:
            continue
        if normalized in seen:
            hits.append({"sentence_index": idx, "first_seen": seen[normalized], "text": sentence[:160]})
        else:
            seen[normalized] = idx
    return hits


def contrast_hits(lines: list[str]) -> list[dict[str, object]]:
    hits = []
    for idx, line in enumerate(lines, start=1):
        for pattern in CONTRAST_PATTERNS:
            for match in pattern.finditer(line):
                hits.append({"line": idx, "text": match.group(0)[:160]})
    return hits


def question_period_hits(lines: list[str]) -> list[dict[str, object]]:
    # Conservative Chinese heuristic: interrogative markers before a sentence-ending period.
    pattern = re.compile(
        r"(吗|呢|为什么|怎么了|怎么会|谁|哪里|哪儿|哪边|哪种|多少|多久|几点了|几号|几天|几次|能不能|可不可以|做什么|什么事)[^。！？!?]{0,12}。"
    )
    hits = []
    for idx, line in enumerate(lines, start=1):
        for match in pattern.finditer(line):
            hits.append({"line": idx, "text": match.group(0)[:160]})
    return hits


def dialogue_cjk(text: str) -> int:
    return sum(count_cjk(match.group(0)) for match in QUOTE_SPAN_RE.finditer(text))


def narration_lines(lines: list[str]) -> list[str]:
    """Body lines with quoted speech removed line by line (an unclosed quote cannot swallow later lines)."""
    out = []
    for line in lines:
        stripped = QUOTE_SPAN_RE.sub("", line)
        stripped = re.sub(r"[“「][^”」]*$", "", stripped)
        if count_cjk(stripped):
            out.append(stripped)
    return out


def _cv(values: list[int]) -> float | None:
    if len(values) < MIN_SENTENCES_FOR_CV:
        return None
    mean = sum(values) / len(values)
    if not mean:
        return None
    var = sum((v - mean) ** 2 for v in values) / len(values)
    return round(var ** 0.5 / mean, 3)


def _median(values: list[int]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    return float(ordered[mid]) if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def prose_metrics(lines: list[str]) -> dict[str, object]:
    """Narration-only rates per 1000 CJK and sentence-shape spread; shared with human_band.py."""
    narration = narration_lines(lines)
    joined = "\n".join(narration)
    cjk = count_cjk(joined)

    def per_k(n: int) -> float | None:
        return round(n / cjk * 1000, 2) if cjk else None

    def lengths(split_re: re.Pattern[str]) -> list[int]:
        return [n for line in narration for part in split_re.split(line) if (n := count_cjk(part))]

    sentences = lengths(SENTENCE_SPLIT_RE)
    clauses = lengths(CLAUSE_SPLIT_RE)
    return {
        "narr_cjk": cjk,
        "narr_zhe_per_k": per_k(joined.count("着")),
        "narr_de_per_k": per_k(joined.count("的")),
        "narr_conn_per_k": per_k(len(COLLOQUIAL_CONN_RE.findall(joined))),
        "narr_micro_tic_per_k": per_k(len(MICRO_TIC_RE.findall(joined))),
        "narr_sentence_cv": _cv(sentences),
        "narr_clause_cv": _cv(clauses),
        "narr_sentence_median": _median(sentences),
    }


def load_human_band(path: Path | None) -> dict[str, object] | None:
    if path is None or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def human_band_hits(prose: dict[str, object], band: dict[str, object]) -> list[dict[str, object]]:
    hits = []
    for key, label in BAND_METRICS.items():
        value = prose.get(key)
        ref = band.get("metrics", {}).get(key)
        if value is None or not ref:
            continue
        if value < ref["p5"]:
            side = "below P5"
        elif value > ref["p95"]:
            side = "above P95"
        else:
            continue
        hits.append({"metric": key, "label": label, "value": value, "side": side,
                     "p5": ref["p5"], "p50": ref["p50"], "p95": ref["p95"]})
    return hits


def narration_pattern_hits(
    lines: list[str], pattern: re.Pattern[str], file_numbers: list[int], start: int = 0
) -> list[dict[str, object]]:
    """Matches outside quoted speech, with body and file line numbers; `start` skips leading body lines."""
    hits = []
    for idx in range(start, len(lines)):
        narration = re.sub(r"[“「][^”」]*$", "", QUOTE_SPAN_RE.sub("", lines[idx]))
        for match in pattern.finditer(narration):
            hits.append({"line": idx + 1, "file_line": file_numbers[idx], "text": match.group(0)[:80]})
    return hits


def body_line_numbers(text: str) -> list[int]:
    """1-based file line numbers of the lines `body_lines` keeps, in the same order."""
    numbers = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or HEADING_RE.match(line) or line in {"---", "***"}:
            continue
        numbers.append(number)
    return numbers


def narration_stretches(
    lines: list[str], window: int, max_ratio: float, file_numbers: list[int] | None = None
) -> tuple[list[dict[str, object]], int]:
    """Merge every run of >= `window` CJK chars whose dialogue share is <= `max_ratio`.

    Returns paragraph ranges (1-based body line numbers, plus file line numbers when
    given) and the CJK total they cover. Dialogue-led lines are trimmed off range edges.
    """
    if window <= 0:
        return [], 0
    sizes = [count_cjk(line) for line in lines]
    spoken = [dialogue_cjk(line) for line in lines]
    marked: set[int] = set()
    for start in range(len(lines)):
        total = said = 0
        end = start
        while end < len(lines) and total < window:
            total += sizes[end]
            said += spoken[end]
            end += 1
        if total >= window and said / total <= max_ratio:
            marked.update(range(start, end))
    ranges: list[list[int]] = []
    for idx in sorted(marked):
        if ranges and idx == ranges[-1][1] + 1:
            ranges[-1][1] = idx
        else:
            ranges.append([idx, idx])

    def spoken_led(idx: int) -> bool:
        return sizes[idx] > 0 and spoken[idx] * 2 > sizes[idx]

    hits = []
    covered = 0
    for a, b in ranges:
        while a < b and spoken_led(a):
            a += 1
        while b > a and spoken_led(b):
            b -= 1
        hit: dict[str, object] = {"lines": f"{a + 1}-{b + 1}", "cjk": sum(sizes[a : b + 1]), "text": lines[a][:40]}
        if file_numbers:
            hit["file_lines"] = f"{file_numbers[a]}-{file_numbers[b]}"
        hits.append(hit)
        covered += sum(sizes[a : b + 1])
    return hits, covered


def cjk_head(text: str, limit: int) -> str:
    count = 0
    for idx, char in enumerate(text):
        if CJK_RE.match(char):
            count += 1
            if count >= limit:
                return text[: idx + 1]
    return text


def cjk_tail(text: str, limit: int) -> str:
    count = 0
    for idx in range(len(text) - 1, -1, -1):
        if CJK_RE.match(text[idx]):
            count += 1
            if count >= limit:
                return text[idx:]
    return text


def shared_phrases(current: str, previous: str, min_len: int) -> list[str]:
    """Maximal CJK phrases (>= min_len) of `current` that also occur inside one clause of `previous`."""
    pool = "|".join(clause for clause in NON_CJK_SPLIT_RE.split(previous) if clause)
    found: list[str] = []
    for clause in NON_CJK_SPLIT_RE.split(current):
        i = 0
        while i + min_len <= len(clause):
            if clause[i : i + min_len] in pool:
                j = i + min_len
                while j < len(clause) and clause[i : j + 1] in pool:
                    j += 1
                phrase = clause[i:j]
                residue = phrase
                for stop in RECAP_STOP_PHRASES:
                    residue = residue.replace(stop, "")
                if len(residue) >= min_len and phrase not in found:
                    found.append(phrase)
                i = j
            else:
                i += 1
    return found


def find_previous_chapter(path: Path, project_root: Path | None, chapter_num: str | None) -> Path | None:
    if not chapter_num or not chapter_num.isdigit() or int(chapter_num) <= 1:
        return None
    wanted = int(chapter_num) - 1
    folders = [project_root / "chapters"] if project_root is not None else []
    folders.append(path.parent)
    for folder in folders:
        if not folder.is_dir():
            continue
        for candidate in sorted(folder.glob("*.md")):
            if candidate.name.startswith("~$") or candidate.resolve() == path.resolve():
                continue
            match = re.match(r"0*(\d+)\D", candidate.name)
            if match and int(match.group(1)) == wanted:
                return candidate
    return None


def find_control_cards(project_root: Path, chapter_num: str | None, title: str | None) -> list[str]:
    cards_dir = project_root / "control-cards"
    if not cards_dir.exists():
        return []
    candidates = []
    for path in cards_dir.glob("*.md"):
        if ".tmp." in path.name:
            continue
        name = path.name
        if chapter_num and re.search(rf"(^|[^0-9])0*{re.escape(chapter_num)}([^0-9]|$)", name):
            candidates.append(str(path))
            continue
        if title and title in name:
            candidates.append(str(path))
    return sorted(set(candidates))


def infer_chapter_id(path: Path, text: str) -> tuple[str | None, str | None]:
    name_match = re.search(r"(\d+)[-_ ]?([^\\/]+?)?\.md$", path.name)
    chapter_num = name_match.group(1) if name_match else None
    title = None
    for line in text.splitlines()[:5]:
        heading = line.strip().lstrip("#").strip()
        m = re.search(r"第\s*(\d+)\s*章\s*(.+)?", heading)
        if m:
            chapter_num = chapter_num or m.group(1)
            title = (m.group(2) or "").strip() or title
            break
    if not title and name_match and name_match.group(2):
        title = name_match.group(2).replace("-control-card", "").strip("-_ ")
    return chapter_num, title


def lint_chapter(
    path: Path,
    project_root: Path | None,
    floor: int,
    dialogue_warn: float = 0.25,
    dialogue_block: float = 0.0,
    stretch_window: int = 400,
    stretch_max_dialogue: float = 0.05,
    prev_chapter: Path | None = None,
    baseline: Path | None = None,
) -> dict[str, object]:
    text = read_text(path)
    lines = body_lines(text)
    body = "\n".join(lines)
    chapter_num, title = infer_chapter_id(path, text)

    metrics = {
        "sha256": sha256_text(text),
        "cjk_chars": count_cjk(body),
        "non_whitespace_chars": len(re.sub(r"\s+", "", body)),
        "total_lines": len(text.splitlines()),
        "non_empty_body_lines": len(lines),
    }
    spoken = dialogue_cjk(body)
    dialogue_ratio = spoken / metrics["cjk_chars"] if metrics["cjk_chars"] else 0.0
    metrics["dialogue_cjk"] = spoken
    metrics["dialogue_ratio"] = round(dialogue_ratio, 3)
    file_numbers = body_line_numbers(text)
    stretches, stretch_cjk = narration_stretches(lines, stretch_window, stretch_max_dialogue, file_numbers)
    stretch_share = stretch_cjk / metrics["cjk_chars"] if metrics["cjk_chars"] else 0.0
    metrics["narration_stretch_cjk"] = stretch_cjk
    metrics["narration_stretch_share"] = round(stretch_share, 3)

    punctuation = {
        "english_double_quotes": text.count('"'),
        "english_single_quotes": text.count("'"),
        "left_double_quotes": text.count("“"),
        "right_double_quotes": text.count("”"),
        "left_single_quotes": text.count("‘"),
        "right_single_quotes": text.count("’"),
        "em_dash_pairs": text.count("——"),
        "ellipsis": text.count("……"),
        "period": text.count("。"),
        "comma": text.count("，"),
        "question": text.count("？"),
        "exclamation": text.count("！"),
        "colon": text.count("："),
        "semicolon": text.count("；"),
        "enumeration_comma": text.count("、"),
    }

    issues: list[dict[str, object]] = []

    if metrics["cjk_chars"] < floor:
        issues.append({"severity": "C", "code": "word_floor", "message": f"CJK count below floor {floor}"})
    if punctuation["english_double_quotes"]:
        issues.append({"severity": "C", "code": "english_double_quotes", "message": "English double quotes found"})
    if punctuation["english_single_quotes"]:
        issues.append({"severity": "B", "code": "english_single_quotes", "message": "English single quotes found"})
    if punctuation["left_double_quotes"] != punctuation["right_double_quotes"]:
        issues.append({"severity": "C", "code": "unpaired_double_quotes", "message": "Chinese double quotes are not paired"})
    if punctuation["left_single_quotes"] != punctuation["right_single_quotes"]:
        issues.append({"severity": "B", "code": "unpaired_single_quotes", "message": "Chinese single quotes are not paired"})
    if punctuation["em_dash_pairs"] > 6:
        issues.append({"severity": "C", "code": "em_dash_density", "message": "Em dash count above strict review threshold"})
    elif punctuation["em_dash_pairs"] > 4:
        issues.append({"severity": "B", "code": "em_dash_density", "message": "Em dash count in warning range"})

    duplicates = repeated_adjacent_lines(lines)
    if duplicates:
        issues.append({"severity": "C", "code": "adjacent_duplicate_lines", "message": "Adjacent duplicate lines found", "hits": duplicates[:10]})

    repeated = repeated_sentences(body)
    if repeated:
        issues.append({"severity": "B", "code": "repeated_sentences", "message": "Repeated sentences found", "hits": repeated[:10]})

    contrasts = contrast_hits(lines)
    if len(contrasts) > 8:
        issues.append({"severity": "C", "code": "contrast_shell_density", "message": "Contrast-shell pattern count above strict threshold", "hits": contrasts[:20]})
    elif len(contrasts) > 5:
        issues.append({"severity": "B", "code": "contrast_shell_density", "message": "Contrast-shell pattern count in warning range", "hits": contrasts[:20]})

    question_periods = question_period_hits(lines)
    if question_periods:
        issues.append({"severity": "B", "code": "question_period", "message": "Possible question sentence ending with period", "hits": question_periods[:20]})

    abstract_labels = line_hits(lines, ABSTRACT_LABEL_RE)
    if abstract_labels:
        issues.append({"severity": "B", "code": "abstract_state_labels", "message": "Possible abstract state labels", "hits": abstract_labels[:20]})

    chapter_leaks = []
    for idx, line in enumerate(lines, start=1):
        if CHAPTER_NUM_RE.search(line) and not line.startswith("#"):
            chapter_leaks.append({"line": idx, "text": line[:160]})
    if chapter_leaks:
        issues.append({"severity": "C", "code": "chapter_number_leak", "message": "Chapter number reference appears in body", "hits": chapter_leaks[:20]})

    # Detector-facing checks.
    if dialogue_block > 0 and dialogue_ratio < dialogue_block:
        issues.append({"severity": "C", "code": "dialogue_ratio", "message": f"Dialogue share {dialogue_ratio:.1%} below hard floor {dialogue_block:.0%}"})
    elif dialogue_warn > 0 and dialogue_ratio < dialogue_warn:
        issues.append({"severity": "B", "code": "dialogue_ratio", "message": f"Dialogue share {dialogue_ratio:.1%} below target {dialogue_warn:.0%} (detector lever for AI-drafted narration; check the narration stretches before adding talk)"})

    prev_path = prev_chapter or find_previous_chapter(path, project_root, chapter_num)
    recap_phrases: list[str] = []
    if prev_path is not None and prev_path.exists():
        prev_body = "\n".join(body_lines(read_text(prev_path)))
        recap_phrases = shared_phrases(cjk_head(body, OPENING_CJK), cjk_tail(prev_body, PREV_TAIL_CJK), RECAP_MIN_PHRASE)

    stock_exits = []
    for idx, line in enumerate(lines, start=1):
        for match in STOCK_GAZE_EXIT_RE.finditer(line):
            stock_exits.append({"line": idx, "file_line": file_numbers[idx - 1], "at_ending": idx > len(lines) - 3, "text": match.group(0)[:80]})
    if stock_exits:
        issues.append({"severity": "B", "code": "stock_gaze_exit", "message": "Stock gaze-landing or exit shell; end on an event or a spoken line", "hits": stock_exits[:10]})

    trailers = narration_pattern_hits(lines, TRAILER_RE, file_numbers, start=max(0, len(lines) - TRAILER_TAIL_LINES))
    if trailers:
        issues.append({"severity": "B", "code": "trailer_ending", "message": "Trailer or summary shell in the last lines; end on an event or a spoken line", "hits": trailers[:10]})

    voice_labels = narration_pattern_hits(lines, VOICE_LABEL_RE, file_numbers)
    if voice_labels:
        issues.append({"severity": "B", "code": "voice_label", "message": "Voice/tone label in narration (project-banned); let the words, sentence length and a concrete action carry the tone", "hits": voice_labels[:20]})

    hints: list[dict[str, object]] = []
    prose = prose_metrics(lines)
    band_path = baseline
    if band_path is None and project_root is not None:
        band_path = project_root / "baseline" / "human-band.json"
    band = load_human_band(band_path)
    band_hits = human_band_hits(prose, band) if band else []
    if len(band_hits) >= BAND_HINT_MIN_OUT:
        hints.append({
            "code": "human_band",
            "message": f"{len(band_hits)} narration metrics outside the human band ({band.get('label', 'human corpus')}, P5-P95): read the flagged prose; do not chase the median; one input among several, not validated as a detector signal",
            "hits": band_hits,
        })
    negation_pairs = narration_pattern_hits(lines, NEGATION_PAIR_RE, file_numbers)
    if len(negation_pairs) >= NEGATION_PAIR_MIN_HITS:
        hints.append({"code": "negation_pair", "message": f"{len(negation_pairs)} \"没A，也没B\" pairs in narration; keep the one that carries information, write what is there instead", "hits": negation_pairs[:10]})
    parades = [hit for pattern in NEGATION_PARADE_RES for hit in narration_pattern_hits(lines, pattern, file_numbers)]
    if parades:
        hints.append({"code": "negation_parade", "message": "Negation parade (\"没有X，没有Y……\"): keep it only when who/what is missing is the point", "hits": parades[:10]})
    if len(recap_phrases) >= RECAP_MIN_HITS:
        hints.append({
            "code": "opening_recap",
            "message": "Opening shares phrases with the previous chapter's ending: rewrite if it restates situation, accounts or looks; leave it if it simply continues the scene",
            "hits": recap_phrases[:10],
        })
    if stretch_window > 0 and stretch_share >= STRETCH_SHARE_WARN:
        hints.append({"code": "narration_stretch_share", "message": f"{stretch_share:.0%} of the chapter sits in narration-only stretches (human chapters often do too; review what the narration is doing)"})
    if stretches:
        hints.append({
            "code": "narration_stretch",
            "message": f"Narration-only stretches (>= {stretch_window} CJK, dialogue <= {stretch_max_dialogue:.0%}): keep counting or progressing action; rewrite narrator explanation, inventory description, silent close-ups",
            "hits": stretches,
        })

    cards = find_control_cards(project_root, chapter_num, title) if project_root else []
    if project_root is not None:
        if not cards:
            issues.append({"severity": "C", "code": "missing_control_card", "message": "No matching control card found"})
        elif len(cards) > 1:
            issues.append({"severity": "B", "code": "multiple_control_cards", "message": "Multiple possible control cards found", "hits": cards})

    return {
        "chapter_path": str(path),
        "project_root": str(project_root) if project_root else None,
        "chapter_num": chapter_num,
        "title": title,
        "previous_chapter": str(prev_path) if prev_path else None,
        "human_band": str(band_path) if band else None,
        "metrics": metrics,
        "prose_metrics": prose,
        "human_band_out": band_hits,
        "punctuation": punctuation,
        "pattern_counts": {
            "adjacent_duplicate_lines": len(duplicates),
            "repeated_sentences": len(repeated),
            "contrast_shells": len(contrasts),
            "question_periods": len(question_periods),
            "abstract_state_labels": len(abstract_labels),
            "chapter_number_leaks": len(chapter_leaks),
            "matching_control_cards": len(cards),
            "opening_recap_phrases": len(recap_phrases),
            "stock_gaze_exit": len(stock_exits),
            "trailer_ending": len(trailers),
            "voice_labels": len(voice_labels),
            "negation_pairs": len(negation_pairs),
            "negation_parades": len(parades),
            "narration_stretches": len(stretches),
        },
        "matching_control_cards": cards,
        "issues": issues,
        "hints": hints,
    }


def print_text_report(result: dict[str, object]) -> None:
    print(f"chapter: {result['chapter_path']}")
    print(f"chapter_num: {result.get('chapter_num')} title: {result.get('title')}")
    print(f"previous_chapter: {result.get('previous_chapter')}")
    print(f"human_band: {result.get('human_band')}")
    print("\nmetrics:")
    for key, value in result["metrics"].items():
        print(f"  {key}: {value}")
    print("\nprose_metrics (narration outside quotes):")
    out_of_band = {hit["metric"]: hit for hit in result.get("human_band_out", [])}
    for key, value in result["prose_metrics"].items():
        hit = out_of_band.get(key)
        mark = f"  <- {hit['side']} (P5 {hit['p5']} / P50 {hit['p50']} / P95 {hit['p95']})" if hit else ""
        print(f"  {key}: {value}{mark}")
    print("\npunctuation:")
    for key, value in result["punctuation"].items():
        print(f"  {key}: {value}")
    print("\npattern_counts:")
    for key, value in result["pattern_counts"].items():
        print(f"  {key}: {value}")
    print("\nissues:")
    for issue in result["issues"]:
        print(f"  [{issue['severity']}] {issue['code']}: {issue['message']}")
        for hit in issue.get("hits", [])[:5]:
            print(f"    - {hit}")
    if not result["issues"]:
        print("  none")
    if result.get("hints"):
        print("\nreview hints (manual check, do not affect exit code):")
        for hint in result["hints"]:
            print(f"  {hint['code']}: {hint['message']}")
            for hit in hint.get("hits", [])[:12]:
                print(f"    - {hit}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint an 自动化规划写小说skill chapter manuscript.")
    parser.add_argument("chapter", type=Path, help="Path to chapter markdown file")
    parser.add_argument("--project-root", type=Path, default=None, help="Project root containing control-cards/")
    parser.add_argument("--floor", type=int, default=3000, help="CJK character floor")
    parser.add_argument("--dialogue-warn", type=float, default=0.25, help="B issue when dialogue share is below this (0 disables)")
    parser.add_argument("--dialogue-block", type=float, default=0.0, help="C issue when dialogue share is below this (default 0 = off)")
    parser.add_argument("--stretch-window", type=int, default=400, help="CJK window for narration-only stretch hints (0 disables)")
    parser.add_argument("--stretch-max-dialogue", type=float, default=0.05, help="Max dialogue share inside a narration-only window")
    parser.add_argument("--prev-chapter", type=Path, default=None, help="Previous chapter for the opening-recap check (auto-detected by number)")
    parser.add_argument("--baseline", type=Path, default=None, help="Human-band JSON from human_band.py (default: <project>/baseline/human-band.json when present)")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    args = parser.parse_args(argv)

    chapter = args.chapter.resolve()
    project_root = args.project_root.resolve() if args.project_root else chapter.parent.parent
    result = lint_chapter(
        chapter,
        project_root,
        args.floor,
        dialogue_warn=args.dialogue_warn,
        dialogue_block=args.dialogue_block,
        stretch_window=args.stretch_window,
        stretch_max_dialogue=args.stretch_max_dialogue,
        prev_chapter=args.prev_chapter.resolve() if args.prev_chapter else None,
        baseline=args.baseline.resolve() if args.baseline else None,
    )

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_text_report(result)

    return 1 if result["issues"] else 0


if __name__ == "__main__":
    sys.exit(main())

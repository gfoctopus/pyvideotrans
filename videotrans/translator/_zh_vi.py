"""Strict, context-aware translation for the VieNeu dialogue profile."""

import copy
import json
import math
import re
import time
from pathlib import Path

from videotrans.configure._paths import ROOT_DIR
from videotrans.configure.config import settings, tr
from videotrans.configure.excepts import TranslateSrtError
from videotrans.util.vieneu_project import pause_ms, same_turn

_NON_SPEECH = re.compile(r"[\[【（(](?:音乐|音樂|背景音乐|背景音樂|掌声|掌聲|音效)[\]】）)]")


def batches(rows, size):
    """Keep short continuations together, even when a sentence crosses a batch."""
    batch, groups = [], []
    for row in rows:
        continuation = (
            batch
            and (same_turn(batch[-1], row) or (
                row.get("continues") and not batch[-1].get("speaker_id") and not row.get("speaker_id")
                and batch[-1]["line"] + 1 == row["line"]
                and 0 <= row["start_time"] - batch[-1]["end_time"] <= 300
            ))
            and not _NON_SPEECH.fullmatch(batch[-1]["text"].strip())
            and not _NON_SPEECH.fullmatch(row["text"].strip())
            and not re.search(r'[。！？!?…；;."”」]$', batch[-1]["text"].rstrip())
            and not row["text"].lstrip().startswith(("—", "-", "【", "["))
        )
        if len(batch) >= size and (not continuation or len(batch) >= size + 3):
            yield batch, groups
            batch, groups, continuation = [], [], False
        if continuation:
            if not groups or groups[-1][-1] != len(batch) - 1:
                groups.append([len(batch) - 1])
            groups[-1].append(len(batch))
        batch.append(row)
    if batch:
        yield batch, groups


def parse_result(raw, rows, srt):
    # Check the original IDs before the general SRT reader renumbers the blocks.
    raw = raw.strip().replace("\r\n", "\n")
    blocks = re.split(r"\n[ \t]*\n+", raw) if srt else raw.splitlines()
    if len(blocks) != len(rows):
        raise ValueError(f"expected {len(rows)} blocks, got {len(blocks)}")
    texts = []
    for i, (row, block) in enumerate(zip(rows, blocks)):
        if srt:
            lines = block.splitlines()
            valid = (
                len(lines) >= 3 and lines[0].strip() == str(row["line"]) and lines[1].strip() == row["time"]
            )
            text = " ".join(lines[2:]).strip()
        else:
            match = re.fullmatch(rf"\s*\[{i}\]\s*(.*)", block)
            valid = bool(match)
            text = match[1].strip() if match else ""
        if valid and _NON_SPEECH.fullmatch(row["text"].strip()):
            texts.append("[nhạc]" if "音" in row["text"] and "效" not in row["text"] else "[âm thanh]")
            continue
        if (
            not valid
            or not text
            or re.search(r"[\u3400-\u9fff]|-->|\[.*?\]|\x60{3}", text)
            or not any(c.isalnum() for c in text)
        ):
            raise ValueError(f"invalid translation at line {row['line']}")
        texts.append(text)
    return texts


def check_quantities(rows, texts, groups):
    """Compare unambiguous numeric values within each allowed reordering boundary."""
    from decimal import Decimal

    spans = {g[0]: g for g in groups}
    i = 0
    while i < len(rows):
        span = spans.get(i, [i])
        source = "".join(rows[j]["text"] for j in span)
        translated = " ".join(texts[j] for j in span)
        i += len(span)
        # Dates, ranges and mixed Han/Arabic numerals need contextual review.
        if not re.search(r"[0-9]", source) or re.search(
            r"\d[,/:年月日号-]|\d(?:万|萬|亿|億)[一二三四五六七八九\d]|[A-Za-z]\d", source
        ):
            continue
        expected = []
        for value, unit in re.findall(r"([0-9]+(?:\.[0-9]+)?)(万|萬|亿|億|[%％]|折)?", source):
            number = Decimal(value)
            if unit in ("万", "萬"):
                number *= 10000
            elif unit in ("亿", "億"):
                number *= 100000000
            elif unit == "折":
                number = 100 - number * 10
            code = value if re.match(r"^0\d", value) else None
            expected.append((number, unit in ("%", "％", "折"), code))
        actual = []
        for value, unit in re.findall(
            r"([0-9]+(?:\.[0-9]{3})*(?:,[0-9]+)?)\s*(nghìn|ngàn|triệu|tỷ|tỉ|%|phần trăm)?", translated.lower()
        ):
            number = Decimal(value.replace(".", "").replace(",", "."))
            number *= {"nghìn": 1000, "ngàn": 1000, "triệu": 10**6, "tỷ": 10**9, "tỉ": 10**9}.get(unit, 1)
            actual.append((number, unit in ("%", "phần trăm"), value if re.match(r"^0\d", value) else None))
        for entry in expected:
            if entry not in actual:
                raise ValueError(f"check number at line {rows[span[0]]['line']}: {entry[2] or entry[0]}")
            actual.remove(entry)


def line_context(row, key, project):
    duration = row["end_time"] - row["start_time"]
    info = {"id": key, "speaker": row["speaker_id"], "ms": duration}
    voice = project["roles"].get(str(row["line"]), project["voice"])
    rate = project["rates"].get(voice)
    if rate:
        pause = pause_ms(project["cues"].get(str(row["line"]), "")) or 0
        info["target_syllables"] = max(1, math.floor((duration - pause) * rate / 1000))
    return info


def shorten_once(engine, header, data, rows, groups, texts, lines):
    """Optional single pass, accepting changes only to long lines with protected facts intact."""
    from videotrans.tts._vieneu_speech import normalize_numbers

    def count(text):
        return len(normalize_numbers(text).split())

    long = [
        i
        for i, info in enumerate(lines)
        if "target_syllables" in info and count(texts[i]) > info["target_syllables"] * 1.1
    ]
    if not long:
        return texts
    ids = [lines[i]["id"] for i in long]
    engine.vieneu_header = (
        header + f"\nChỉ rút gọn các dòng {ids}. Giữ nguyên các dòng còn lại. "
        "Trả đủ toàn bộ lô theo đúng định dạng. Bản dịch trước:\n" + json.dumps(texts, ensure_ascii=False)
    )
    try:
        candidate = parse_result(engine._item_task(data) or "", rows, engine.aisendsrt)
        check_quantities(rows, candidate, groups)
    except (TranslateSrtError, ValueError):
        return texts
    protected = re.compile(
        r"\d+(?:[.,]\d+)*%?|\b(?:không|chưa|đừng|chẳng|có lẽ|khoảng|hơn|gần|phải|cần|triệu|tỷ|nghìn)\b",
        re.IGNORECASE,
    )
    names = engine.vieneu_project["names"].values()
    for i in long:
        before, after = texts[i], candidate[i]
        if (
            count(after) < count(before)
            and protected.findall(before.casefold()) == protected.findall(after.casefold())
            and all(name not in before or name in after for name in names)
        ):
            texts[i] = after
    return texts


def translate(engine):
    project = engine.vieneu_project
    srt = engine.aisendsrt
    rows = [
        dict(row.items(), speaker_id=project["speakers"].get(str(row["line"])) or row.get("spk") or None,
             continues=row["line"] in project.get("continuations", ()))
        for row in engine.text_list
    ]
    root = Path(ROOT_DIR) / "videotrans"
    template = (root / "prompts/zh_vi_vieneu.txt").read_text(encoding="utf-8")
    glossary = root / "glossary.txt"
    if glossary.is_file():
        template += "\nGlossary\n" + glossary.read_text(encoding="utf-8-sig")
    if settings.get("ultimate_mini"):
        template += "\nƯu tiên cách nói ngắn nhất vẫn giữ đủ ý và sắc thái."
    template += (
        "\nTrả đúng SRT, sao chép nguyên số và mốc giờ, cách khối bằng dòng trống."
        if srt
        else "\nTrả đúng một dòng [i] bản dịch cho mỗi chỉ số i như INPUT, bắt đầu từ 0."
    )
    result = []
    for batch, groups in batches(rows, engine.trans_thread):
        if engine._exit():
            return
        offset = len(result)
        ids = [r["line"] if srt else i for i, r in enumerate(batch)]
        context = {
            "source": engine.common_source_code,
            "names": project["names"],
            "notes": project["notes"],
            "previous": [
                (r["text"], t["text"]) for r, t in zip(rows[max(0, offset - 3) : offset], result[-3:])
            ],
            "next": [r["text"] for r in rows[offset + len(batch) : offset + len(batch) + 3]],
            "SAME_SENTENCE": [[ids[i] for i in g] for g in groups],
            "lines": [line_context(r, key, project) for key, r in zip(ids, batch)],
        }
        data = (
            "\n\n".join(f"{r['line']}\n{r['time']}\n{r['text']}" for r in batch)
            if srt
            else "\n".join(f"[{i}] " + " ".join(r["text"].split()) for i, r in enumerate(batch))
        )
        header = template + "\nCONTEXT\n" + json.dumps(context, ensure_ascii=False, sort_keys=True)
        key = ["zh-vi-3", header, data, project["shorten"], bool(project.get("review_numbers"))]
        cached = engine._get_cache(key)
        error = ""
        engine.signal(text=tr("starttrans") + f" {batch[0]['line']}")
        for attempt in range(2):
            if engine._exit():
                return
            engine.vieneu_header = header + error
            try:
                raw = cached or engine._item_task(data)
                if engine._exit():
                    return
                texts = parse_result(raw or "", batch, srt)
                # Review jobs check quantities after editing and hold mismatches for a human.
                if not project.get("review_numbers"):
                    check_quantities(batch, texts, groups)
            except (ValueError, TranslateSrtError) as exc:
                if attempt:
                    raise TranslateSrtError(f"VieNeu {batch[0]['line']}–{batch[-1]['line']}: {exc}") from exc
                problem = str(exc) if isinstance(exc, ValueError) else "sai định dạng"
                error = f"\nSửa lỗi đầu ra trước và trả lại toàn bộ INPUT: {problem}"
                cached = None
                continue
            if not cached:
                if project["shorten"] and not attempt:
                    texts = shorten_once(engine, header, data, batch, groups, texts, context["lines"])
                    if engine._exit():
                        return
                    raw = (
                        "\n\n".join(f"{r['line']}\n{r['time']}\n{t}" for r, t in zip(batch, texts))
                        if srt
                        else "\n".join(f"[{i}] {t}" for i, t in enumerate(texts))
                    )
                engine._set_cache(key, raw)
            break
        for row, text in zip(engine.text_list[offset : offset + len(batch)], texts):
            translated = copy.copy(row)
            translated["text"] = text
            result.append(translated)
        if srt:
            raw = "\n\n".join(f"{r['line']}\n{r['time']}\n{t}" for r, t in zip(batch, texts))
        else:
            raw = "\n".join(texts)
        engine.signal(text=raw.strip() + "\n", type="subtitle")
        time.sleep(engine.wait_sec)
    return result

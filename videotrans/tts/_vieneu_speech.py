"""Prepare the speech channel without changing text used for display or editing."""

import re
import unicodedata
from functools import lru_cache
from time import monotonic

from videotrans.util.vieneu_project import enabled, load_project, pause_ms

_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
_UNITS = ("", "nghìn", "triệu", "tỷ", "nghìn tỷ", "triệu tỷ")
# Match whole numeric tokens first. Leave dates, versions, fractions and ranges alone.
_NUMBER = re.compile(r"(?<![\w./:+-])([0-9]+(?:[.,:/-][0-9]+)*)(%?)(?!\w|[.,:/-]\d)")
_CODE = re.compile(
    r"(?:\bmã(?: số| xác nhận| OTP)?|\bOTP|\bPIN|\bsố điện thoại)(?: là)?\s*:?\s*$", re.IGNORECASE
)
_SOUND = {
    "叹气": "[thở dài]",
    "嘆氣": "[thở dài]",
    "笑": "[cười]",
    "清嗓": "[hắng giọng]",
    "嘘": "[shh]",
    "噓": "[shh]",
    "犹豫": "[ừm]",
}


def cardinal(value):
    if not value:
        return _DIGITS[0]
    words = []
    for i in reversed(range(len(_UNITS))):
        part = value // (1000**i) % 1000
        if not part:
            continue
        hundreds, rest = divmod(part, 100)
        tens, ones = divmod(rest, 10)
        if hundreds or (words and part < 100):
            words.extend((_DIGITS[hundreds], "trăm"))
        if tens > 1:
            words.extend((_DIGITS[tens], "mươi"))
        elif tens:
            words.append("mười")
        elif ones and (hundreds or words):
            words.append("lẻ")
        if ones:
            words.append("mốt" if ones == 1 and tens > 1 else "lăm" if ones == 5 and tens else _DIGITS[ones])
        if i:
            words.append(_UNITS[i])
    return " ".join(words)


def normalize_numbers(text):
    def expand(match):
        token, percent = match.groups()
        if not re.fullmatch(r"(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)(?:,[0-9]+)?", token):
            return match[0]
        whole, _, fraction = token.replace(".", "").partition(",")
        if len(whole) > 18:
            return match[0]
        if token.isdigit() and (whole.startswith("0") or _CODE.search(text[: match.start()])):
            spoken = " ".join(_DIGITS[int(d)] for d in whole)
        else:
            spoken = cardinal(int(whole))
        if fraction:
            spoken += " phẩy " + " ".join(_DIGITS[int(d)] for d in fraction)
        return spoken + (" phần trăm" if percent else "")

    return _NUMBER.sub(expand, text)


@lru_cache(maxsize=1)
def verified_tags(window):
    import requests

    from videotrans.configure.constants import VIENEU_API

    try:
        response = requests.get(f"{VIENEU_API}/emotion-tags", timeout=(3, 5))
        response.raise_for_status()
        tags = {item["tag"] for item in response.json()["tags"]}
        return tags.intersection(_SOUND.values())
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return set()


def prepare_line(item, project, *, tags=(), cues=False, local=False):
    line = str(item["line"])
    text = " ".join(unicodedata.normalize("NFC", item["text"]).split())
    text = re.sub(r"</?(?:i|b|u|font|span)\b[^>]*>|\{\\[^}]*\}", "", text, flags=re.IGNORECASE)
    text = re.sub(
        r"【(?:旁白|音乐|音樂)】|\[(?:\d+(?:[.,]\d+)?|nhạc|âm nhạc|âm thanh|music)\]",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"^\s*(?:\[(?:người dẫn chuyện|lời dẫn|narrator)\]|【旁白】)\s*:?\s*", "", text, flags=re.IGNORECASE
    )
    text = re.sub(r"\[(?:cười|thở dài|hắng giọng|ừm|shh)\]", "", text, flags=re.IGNORECASE)
    text = text.translate(str.maketrans("，。？！：；、", ",.?!:;,"))
    rules = project["pronunciation"]
    if rules:
        pattern = "|".join(map(re.escape, sorted(rules, key=len, reverse=True)))
        text = re.sub(r"(?<!\w)(?:" + pattern + r")(?!\w)", lambda m: rules[m[0]], text)
    text = normalize_numbers(" ".join(text.split()))
    if re.search(r"[\u3400-\u9fff\[\]]", text):
        raise ValueError(f"VieNeu {line}: kiểm tra chữ Hán hoặc chú thích chưa xử lý: {text}")
    speech, pause = text, 0
    if cues:
        cue = project["cues"].get(line)
        if not cue:
            match = re.match(r"^\s*[（(【\[]([^）)】\]]+)[）)】\]]", item.get("ref_text", ""))
            cue = _SOUND.get(match[1]) if match else None
        if cue in tags:
            speech = f"{cue} {text}"
        elif cue and pause_ms(cue) is not None:
            pause = pause_ms(cue)
            if not 0 < pause <= 10000 or pause >= item["end_time"] - item["start_time"]:
                raise ValueError(f"VieNeu {line}: khoảng nghỉ vượt thời lượng")
            boundary = re.search(r"[.!?…]\s+(?=\S)", text)
            if not boundary:
                raise ValueError(f"VieNeu {line}: cần hai câu để chèn khoảng nghỉ")
            speech = text[: boundary.end()] + cue + " " + text[boundary.end() :]
        elif cue and cue not in _SOUND.values():
            raise ValueError(f"VieNeu {line}: thẻ không hợp lệ {cue}")
    silent = not any(c.isalnum() for c in text)
    return dict(
        item,
        display_text=item["text"],
        speech_text=speech,
        alignment_text=text,
        pause_ms=pause,
        speaker_id=project["speakers"].get(line),
        vieneu_local=local,
        vieneu_isolated=silent or speech != text,
        vieneu_silent=silent,
    )


def prepare_speech(items, cfg, params, *, video=False):
    source = cfg.source_language_code if video else None
    if not enabled(params, cfg.target_language_code, source):
        return items
    project = load_project(cfg, params, len(items))
    cues = params.get("vieneu_cues", False)
    tags = verified_tags(int(monotonic() // 300)) if cues else ()
    source_path = str(getattr(cfg, "name", None) or cfg.target_sub)
    return [
        prepare_line(
            dict(item, vieneu_input=source_path),
            project,
            tags=tags,
            cues=cues,
            local=params.get("vieneu_local", False),
        )
        for item in items
    ]


def prepare_edit(item, cfg, params):
    # A single edited line must not reuse a previous group's speech or alignment.
    clean = {
        k: v
        for k, v in item.items()
        if not k.startswith("vieneu_")
        and k not in ("speech_text", "alignment_text", "display_text", "pause_ms")
    }
    return prepare_speech([clean], cfg, params)[0]

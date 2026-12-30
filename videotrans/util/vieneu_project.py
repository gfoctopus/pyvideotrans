"""Shared, opt-in VieNeu project settings. Never send pronunciation rules to the translator."""

import json
import math
from pathlib import Path


def enabled(params, target, source=None):
    return bool(
        params.get("vieneu_vi_dialogue", False)
        and target == "vi"
        and (source is None or source in ("zh", "zh-cn", "zh-tw"))
    )


def load_project(cfg, params, count):
    path = Path(getattr(cfg, "name", None) or cfg.target_sub).with_suffix(".vieneu.json")
    project = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    if not isinstance(project, dict):
        raise TypeError(f"{path}: expected a JSON object")
    for field in ("speakers", "names", "pronunciation", "cues", "rates"):
        values = project.setdefault(field, {})
        if not isinstance(values, dict):
            raise TypeError(f"{path}: invalid {field}")
        for key, value in values.items():
            if field == "rates":
                valid = isinstance(value, (float, int)) and math.isfinite(value) and 0 < value < 30
            else:
                valid = isinstance(value, str) and value.strip()
            if not key.strip() or not valid:
                raise ValueError(f"{path}: invalid {field}.{key}")
    speakers = Path(cfg.cache_folder) / "speaker.json"
    if speakers.is_file():
        try:
            labels = json.loads(speakers.read_text(encoding="utf-8-sig"))
        except (ValueError, OSError):
            labels = []
        if isinstance(labels, list) and len(labels) == count:
            for i, label in enumerate(labels, 1):
                if isinstance(label, (int, str)) and str(label).strip():
                    project["speakers"].setdefault(str(i), str(label))
    if not isinstance(project.get("notes", ""), str):
        raise TypeError(f"{path}: notes must be text")
    if project.get("narration", params.get("vieneu_narration", False)) is True:
        for i in range(1, count + 1):
            project["speakers"].setdefault(str(i), "narrator")
    project["notes"] = "\n".join(filter(None, (params.get("vieneu_notes", ""), project.get("notes", ""))))
    project["voice"] = cfg.voice_role
    project["roles"] = {}
    project["shorten"] = project.get("shorten") is True
    if not params.get("vieneu_cues", False):
        project["cues"] = {}
    return project


def same_turn(a, b):
    return (
        a.get("speaker_id") is not None
        and a["speaker_id"] == b.get("speaker_id")
        and a["line"] + 1 == b["line"]
        and 0 <= b["start_time"] - a["end_time"] <= 300
    )


def pause_ms(cue):
    import re

    match = re.fullmatch(r"\[(\d{1,2}(?:[.,]\d{1,3})?)\]", cue)
    if match:
        return round(float(match[1].replace(",", ".")) * 1000)
    return None


def timing_report(items, cfg, signal, *, aligned=False):
    """Measure real WAV durations before time stretching. Keep transcripts out of reports."""
    import wave
    from collections import defaultdict
    from statistics import median

    if not items or "speech_text" not in items[0]:
        return
    samples = defaultdict(list)
    rows = []
    timed = Path(cfg.target_sub).suffix.lower() != ".txt"
    for item in items:
        try:
            with wave.open(str(item["filename"]), "rb") as wav:
                duration = round(1000 * wav.getnframes() / wav.getframerate())
        except (OSError, wave.Error, EOFError):
            continue
        if not aligned:
            item["vieneu_raw_ms"] = duration
            item["vieneu_slot_ms"] = item["end_time"] - item["start_time"] if timed else None
        slot = item.get("vieneu_slot_ms")
        raw_duration = item.get("vieneu_raw_ms", duration)
        count = len(item["alignment_text"].split())
        role = item["role"]
        rows.append(
            {
                "line": item["line"],
                "voice": role,
                "wav_ms": raw_duration,
                "slot_ms": slot,
                "aligned_ms": duration if aligned else None,
                "pause_ms": item["pause_ms"],
                "syllables_estimate": count,
                "overrun": bool(slot and raw_duration > slot * 1.1),
            }
        )
        if (
            raw_duration >= 1000
            and count >= 4
            and not item["vieneu_isolated"]
            and item.get("rate", "+0%") in ("+0%", "0%")
        ):
            samples[role].append(1000 * count / raw_duration)
    rates = {voice: round(median(values), 2) for voice, values in samples.items() if len(values) >= 5}
    stem = Path(getattr(cfg, "name", None) or cfg.target_sub).stem
    path = Path(cfg.target_dir) / (stem + ".vieneu-timing.json")
    try:
        path.write_text(
            json.dumps({"rates": rates, "lines": rows}, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError as exc:
        signal(text=f"VieNeu: {exc}")
        return
    if not aligned:
        signal(text=f"VieNeu: {sum(r['overrun'] for r in rows)} dòng vượt khung hơn 10%. {path}")

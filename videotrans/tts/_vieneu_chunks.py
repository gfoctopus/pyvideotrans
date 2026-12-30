"""Plan requests and find safe subtitle boundaries in synthesized speech."""

import hashlib
import json
import re
import unicodedata
from pathlib import Path


def spoken_text(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def _words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold())


def local_alignment_models():
    from videotrans.configure.config import ROOT_DIR
    from videotrans.configure.constants import FASTER_MODELS_DICT

    models = Path(ROOT_DIR) / "models"
    for name in ("small", "medium", "base", "large-v3-turbo", "large-v3", "large-v2", "large-v1", "tiny"):
        repo = FASTER_MODELS_DICT[name]
        model = models / ("models--" + repo.replace("/", "--"))
        if (model / "model.bin").is_file():
            yield model


def prepare_queue(items, *, refine=False, continuous=True, untimed=False, alignment_model=None):
    """Attach context-sensitive filenames before the caller checks its cache."""
    continuous = continuous and (untimed or alignment_model is not None)
    groups = []
    group = []
    size = 0
    for item in items:
        length = len(spoken_text(item.get("speech_text", item["text"])))
        previous = group[-1] if group else None
        if previous:
            gap = item["start_time"] - previous["end_time"]
            sentence_end = bool(re.search(r'[.!?…]["”»)]*$', previous["text"].rstrip()))
            if (
                not continuous
                or item["role"] != previous["role"]
                or item.get("vieneu_isolated") or previous.get("vieneu_isolated")
                or ("speech_text" in item and (
                    (not untimed and not item.get("speaker_id"))
                    or item.get("speaker_id") != previous.get("speaker_id")
                ))
                or item["line"] != previous["line"] + 1
                or not 0 <= gap <= 300
                or size + length + 1 > (3000 if untimed else 500)
                or (not untimed and item["end_time"] - group[0]["start_time"] > 25000)
                or (not untimed and sentence_end and (gap > 150 or len(group) >= 2))
            ):
                groups.append(group)
                group = []
                size = 0
        group.append(item)
        size += length + 1
    if group:
        groups.append(group)

    prepared = []
    for group in groups:
        speech = "speech_text" in group[0]
        if untimed and len(group) > 1:
            narration = {}
            if speech:
                narration = {key: "\n".join(it[key] for it in group)
                             for key in ("speech_text", "alignment_text", "display_text")}
            group = [{
                **group[0], **narration,
                "text": "\n".join(it["text"] for it in group),
                "end_time": group[-1]["end_time"],
                "vieneu_narration": True,
            }]
        signature = [
            "vieneu-v4-continuous-1", refine, alignment_model if len(group) > 1 else None,
            [(it["text"], it["start_time"], it["end_time"], Path(it["filename"]).name)
             for it in group],
        ]
        if speech:
            signature.append(["zh-vi-1", [(it["speech_text"], it["alignment_text"], it["speaker_id"],
                                          it["vieneu_local"], it["role"]) for it in group]])
        digest = hashlib.sha256(json.dumps(signature, ensure_ascii=False).encode()).hexdigest()
        for index, item in enumerate(group):
            output = Path(item["filename"])
            item["filename"] = str(output.with_name(f"{output.stem}-{digest}{index:04x}.wav"))
            item["vieneu_refine"] = refine
            if len(group) > 1:
                item["vieneu_group"] = digest
                item["vieneu_alignment_model"] = alignment_model
            prepared.append(item)
    return prepared


def subtitle_cuts(texts, words, duration_ms, *, normalize_digits=False):
    """Use only cuts with two confidently recognized, non-overlapping neighbors."""
    tokens = []
    if normalize_digits:
        from videotrans.tts._vieneu_speech import normalize_numbers
    for word in words:
        value = normalize_numbers(word.word) if normalize_digits else word.word
        tokens.extend((token, word) for token in _words(value))
    expected = [_words(text) for text in texts]
    if any(not line for line in expected):
        return None
    if [token for line in expected for token in line] != [token for token, _ in tokens]:
        return None

    cuts = [0]
    index = 0
    for line in expected[:-1]:
        index += len(line)
        before, after = tokens[index - 1][1], tokens[index][1]
        if before is after or min(before.probability, after.probability) < 0.5:
            return None
        if not 0 < before.end <= after.start < duration_ms / 1000:
            return None
        cut = round(500 * (before.end + after.start))
        if cut <= cuts[-1]:
            return None
        cuts.append(cut)
    return cuts + [duration_ms]

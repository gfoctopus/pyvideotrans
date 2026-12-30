import json
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from videotrans.configure.excepts import TranslateSrtError
from videotrans.task.taskcfg import SrtItem
from videotrans.translator import _base, _zh_vi
from videotrans.translator._openaicompat import OpenAICampat
from videotrans.tts import _vieneu
from videotrans.tts._vieneu_chunks import prepare_queue
from videotrans.tts._vieneu_speech import (
    normalize_numbers,
    prepare_line,
    prepare_speech,
)
from videotrans.util.vieneu_project import enabled, load_project, timing_report


@pytest.fixture(autouse=True)
def headless_progress(monkeypatch):
    from videotrans.configure.config import app_cfg

    # Offline tests must not post progress to a mocked Qt event loop.
    monkeypatch.setattr(app_cfg, "exec_mode", "cli")


@pytest.fixture
def cfg(tmp_path):
    return SimpleNamespace(
        cache_folder=tmp_path,
        target_dir=tmp_path,
        target_sub=tmp_path / "vi.srt",
        voice_role="v",
        source_language_code="zh-cn",
        target_language_code="vi",
    )


@pytest.fixture
def project(cfg):
    cfg.target_sub.with_suffix(".vieneu.json").write_text(
        json.dumps(
            {
                "names": {"张伟": "Trương Vĩ"},
                "speakers": {"1": "A", "2": "A", "3": "B"},
                "rates": {"v": 5},
                "cues": {"1": "[0.3]"},
                "pronunciation": {"AI": "ây ai"},
            }
        ),
        encoding="utf-8",
    )
    return load_project(cfg, {"vieneu_cues": True}, 3)


def row(i, text):
    return {
        "line": i,
        "text": text,
        "role": "v",
        "start_time": 1000 * (i - 1),
        "end_time": 1000 * i,
        "filename": f"{i}.wav",
    }


@pytest.mark.parametrize(
    "source,spoken",
    [
        ("Mã 007.", "Mã không không bảy."),
        ("Mã là 1234!", "Mã là một hai ba bốn!"),
        ("2,50%", "hai phẩy năm không phần trăm"),
        ("35.000", "ba mươi lăm nghìn"),
        ("101", "một trăm lẻ một"),
        ("21", "hai mươi mốt"),
        ("1.005", "một nghìn không trăm lẻ năm"),
        ("03/04 A100 1.2.3 19:30", "03/04 A100 1.2.3 19:30"),
        ("120 triệu", "một trăm hai mươi triệu"),
    ],
)
def test_numbers(source, spoken):
    assert normalize_numbers(source) == spoken


@pytest.mark.parametrize(
    "zh,vi",
    [("3.5万", "35.000"), ("1.2億", "120 triệu"), ("打8折", "giảm 20%"), ("2.5%", "2,5%"), ("007", "007")],
)
def test_quantities(zh, vi):
    rows = [row(1, zh)]
    _zh_vi.check_quantities(rows, [vi], [])
    with pytest.raises(ValueError):
        _zh_vi.check_quantities(rows, ["7"], [])


def test_profile_scope_and_speaker_fallback(cfg):
    assert not enabled({}, "vi", "zh-cn")
    params = {"vieneu_vi_dialogue": True}
    assert all(enabled(params, "vi", lang) for lang in ("zh", "zh-cn", "zh-tw"))
    assert not any(enabled(params, "vi", lang) for lang in ("auto", "en", "yue"))
    assert not enabled(params, "en", "zh")
    (cfg.cache_folder / "speaker.json").write_text('["A","B"]')
    assert load_project(cfg, params, 2)["speakers"] == {"1": "A", "2": "B"}
    assert load_project(cfg, params, 1)["speakers"] == {}
    items = [row(1, "123")]
    assert prepare_speech(items, cfg, {}, video=True) is items


@pytest.mark.parametrize("srt", [True, False])
def test_translate_context_retry_cache_and_original_ids(cfg, project, monkeypatch, srt):
    monkeypatch.setattr(_base, "TEMP_ROOT", str(cfg.cache_folder))
    monkeypatch.setattr(_base, "settings", {"trans_thread": 1, "aitrans_thread": 1})
    items = [
        SrtItem(
            line=i,
            text=t,
            start_time=1000 * (i - 1),
            end_time=1000 * i,
            time=f"00:00:0{i - 1},000 --> 00:00:0{i},000",
        )
        for i, t in enumerate(["这是我昨天", "在书店买的书。", "真的吗？"], 1)
    ]
    calls = []

    def run():
        engine = OpenAICampat(
            text_list=items,
            ainame="chatgpt",
            common_target_code="vi",
            common_source_code="zh-cn",
            vieneu_project=project,
            wait_sec=0,
        )
        engine.aisendsrt = srt
        engine.signal = lambda **kw: None
        engine._exit = lambda: False

        def request(data):
            calls.append(engine._get_prompt(data))
            if len(calls) == 1:
                return "bad"
            return (
                data.replace("这是我昨天", "Đây là cuốn sách")
                .replace("在书店买的书。", "tôi mua ở hiệu sách hôm qua.")
                .replace("真的吗？", "Thật à?")
            )

        engine._item_task = request
        return engine.run()

    translated = run()
    assert [it.line for it in translated] == [1, 2, 3]
    assert translated[1].text == "tôi mua ở hiệu sách hôm qua."
    assert items[1].text == "在书店买的书。"
    assert len(calls) == 3
    assert ("[[1, 2]]" if srt else "[[0, 1]]") in calls[0]
    assert "Trương Vĩ" in calls[0] and '"target_syllables": 3' in calls[0]
    assert "Đây là cuốn sách" in calls[2]
    run()
    assert len(calls) == 3
    project["notes"] = "Đổi vai."
    run()
    assert len(calls) == 5


def test_reject_shift_and_tags():
    rows = [dict(row(1, "x"), time="a"), dict(row(2, "y"), time="b")]
    for raw in ("2\na\nX\n\n1\nb\nY", "1\nb\nX\n\n2\na\nY", "1\na\nX\n\n2\nb\n[cười] Y"):
        with pytest.raises(ValueError):
            _zh_vi.parse_result(raw, rows, True)
    for raw in ("[1] A\n[0] B", "[0] \n[1] B", "[0] 我\n[1] B"):
        with pytest.raises(ValueError):
            _zh_vi.parse_result(raw, rows, False)


def test_separate_display_cues_and_cache(cfg, project):
    items = [row(1, "Khoan. Mã là 007."), row(2, "AI"), row(3, "Thật à?")]
    normal = prepare_speech(items, cfg, {"vieneu_vi_dialogue": True}, video=True)
    grouped = prepare_queue(normal, alignment_model="small")
    assert grouped[0]["vieneu_group"] == grouped[1]["vieneu_group"]
    assert "vieneu_group" not in grouped[2]
    assert grouped[1]["speech_text"] == "ây ai"
    assert items[1]["text"] == "AI"
    assert (
        prepare_queue([prepare_line(items[0], project, local=True)])[0]["filename"]
        != (prepare_queue([prepare_line(items[0], project)])[0]["filename"])
    )
    first = prepare_line(items[0], project, cues=True)
    assert first["speech_text"] == "Khoan. [0.3] Mã là không không bảy."
    assert first["alignment_text"] == "Khoan. Mã là không không bảy."
    assert first["pause_ms"] == 300
    assert (
        "vieneu_group"
        not in prepare_queue([first, prepare_line(items[1], project)], alignment_model="small")[0]
    )
    assert first["text"] == items[0]["text"]


def test_sound_allowlist_and_bracket_safety(project):
    item = dict(row(2, "[1] Lại nữa à?"), ref_text="（叹气）又来？")
    assert prepare_line(item, project, cues=True)["speech_text"] == "Lại nữa à?"
    assert prepare_line(item, project, tags={"[thở dài]"}, cues=True)["speech_text"] == "[thở dài] Lại nữa à?"
    assert prepare_line(row(2, "[nhạc]"), project)["vieneu_silent"]
    with pytest.raises(ValueError):
        prepare_line(row(2, "张"), project)
    with pytest.raises(ValueError):
        prepare_line(row(2, "[buồn] A"), project)


def test_payload_boundaries_and_local_dictionary(tmp_path, monkeypatch):
    item = row(1, "display")
    engine = _vieneu.VieNeuTTS(queue_tts=[item])
    engine.api_key, engine.speed, engine.refine = "fake", 1, False
    client = MagicMock()
    monkeypatch.setattr(_vieneu, "OpenAI", client)
    engine._synthesize_long = MagicMock()
    target = tmp_path / "speech.wav"
    engine._synthesize(dict(item, speech_text="a" * 1500, vieneu_local=True), target)
    create = client.return_value.__enter__.return_value.audio.speech.with_streaming_response.create
    assert create.call_args.kwargs["input"] == "a" * 1500
    assert create.call_args.kwargs["extra_body"] == {"aiRefine": False, "applyPronunciation": False}
    engine._synthesize(dict(item, speech_text="a" * 1501, vieneu_local=True), target)
    engine._synthesize_long.assert_called_once_with("a" * 1501, "v", False, target, local=True)


def test_timing_report(cfg, project):
    items = []
    for i in range(1, 6):
        item = prepare_line(row(i, "Về đến nhà chưa?"), project)
        item["filename"] = str(cfg.cache_folder / item["filename"])
        with wave.open(item["filename"], "wb") as w:
            w.setparams((1, 2, 8000, 0, "NONE", ""))
            w.writeframes(bytes(20000))
        items.append(item)
    timing_report(items, cfg, lambda **kw: None)
    data = json.loads((cfg.target_dir / "vi.vieneu-timing.json").read_text())
    assert data["rates"] == {"v": 3.2}
    assert data["lines"][0]["overrun"]
    assert "Về" not in str(data)


def test_edit_recomputes_speech_without_group(cfg, project):
    from videotrans.tts._vieneu_speech import prepare_edit

    params = {"vieneu_vi_dialogue": True}
    items = prepare_speech([row(1, "A"), row(2, "B")], cfg, params)
    group = prepare_queue(items, alignment_model="small")
    group[0]["text"] = "Mã 008."
    edited = prepare_edit(group[0], cfg, params)
    assert edited["speech_text"] == "Mã không không tám."
    assert "vieneu_group" not in edited
    assert "speech_text" not in prepare_edit(group[0], cfg, {})


def test_shorten_preserves_facts_and_does_not_rewrite_other_lines(project):
    rows = [row(1, "我还没到。"), row(2, "嗯。")]
    texts = ["Tôi vẫn còn chưa đến.", "Ừ."]
    engine = SimpleNamespace(
        aisendsrt=False, vieneu_project=project, _item_task=MagicMock(return_value="[0] Đến rồi.\n[1] Vâng.")
    )
    lines = [{"id": 0, "target_syllables": 3}, {"id": 1}]
    assert _zh_vi.shorten_once(engine, "", "", rows, [], texts.copy(), lines) == texts
    engine._item_task.return_value = "[0] Chưa đến.\n[1] Vâng."
    assert _zh_vi.shorten_once(engine, "", "", rows, [], texts.copy(), lines) == ["Chưa đến.", "Ừ."]


def test_digit_alignment_never_cuts_inside_asr_word():
    from videotrans.tts._vieneu_chunks import subtitle_cuts

    words = [
        SimpleNamespace(word="35.000", start=0, end=0.5, probability=0.99),
        SimpleNamespace(word="tệ", start=0.7, end=0.9, probability=0.99),
    ]
    assert subtitle_cuts(["ba mươi lăm nghìn", "tệ"], words, 1000, normalize_digits=True) == [0, 600, 1000]
    assert subtitle_cuts(["ba mươi", "lăm nghìn tệ"], words, 1000, normalize_digits=True) is None


def test_video_deepseek_to_vieneu_without_network(tmp_path, monkeypatch):
    from videotrans import tts
    from videotrans.configure import config
    from videotrans.task import _stage_dubbing
    from videotrans.task.taskcfg import TaskCfgVTT
    from videotrans.task.trans_create import TransCreate
    from videotrans.translator._deepseek import DeepSeek

    for k, v in (("exec_mode", "cli"), ("line_roles", {}), ("stoped_uuid_set", set())):
        monkeypatch.setattr(config.app_cfg, k, v)
    monkeypatch.setattr(config.params, "vieneu_vi_dialogue", True, raising=False)
    monkeypatch.setattr(config.params, "vieneu_cues", False, raising=False)
    monkeypatch.setattr(config.params, "vieneu_continuous", False, raising=False)
    monkeypatch.setattr(_base, "TEMP_ROOT", str(tmp_path))
    monkeypatch.setattr(_base, "settings", {"aisendsrt": True})
    monkeypatch.setattr(_stage_dubbing, "DUBBING_CACHE", str(tmp_path))
    video = tmp_path / "test.mp4"
    video.with_suffix(".vieneu.json").write_text('{"notes":"VOICE_NOTE"}')
    task = TransCreate(
        cfg=TaskCfgVTT(
            name=str(video),
            noextname="test",
            uuid="test-vn",
            target_dir=str(tmp_path / "out"),
            cache_folder=str(tmp_path / "tmp"),
            source_language_code="zh-cn",
            target_language_code="vi",
            voice_role="v",
            tts_type=tts.VIENEU_TTS,
        )
    )
    for path in (task.cfg.cache_folder, task.cfg.target_dir):
        Path(path).mkdir(exist_ok=True)
    Path(task.cfg.source_sub).write_text(
        "1\n00:00:00,000 --> 00:00:02,000\n请输入代码007。\n", encoding="utf8"
    )

    def completion(self, kwargs):
        prompt = kwargs["messages"][1]["content"]
        assert "VOICE_NOTE" in prompt
        output = prompt.split("\nINPUT\n")[-1].replace("请输入代码007。", "Nhập mã 007.")
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=output))])

    monkeypatch.setattr(DeepSeek, "_create_completion", completion)
    monkeypatch.setattr(_stage_dubbing, "run_tts", MagicMock())
    task.trans()
    task.dubbing()
    assert task.queue_tts[0]["speech_text"] == "Nhập mã không không bảy."
    assert "Nhập mã 007." in Path(task.cfg.target_sub).read_text(encoding="utf8")


def test_reference_corpus(project):
    import csv

    path = Path(__file__).resolve().parents[1] / "docs/vieneu-zh-vi-cases.tsv"
    with path.open(encoding="utf-8") as handle:
        cases = list(csv.DictReader(handle, delimiter="\t"))
    assert len(cases) == 60
    for case in cases:
        zh, vi = case["zh"].split("|"), case["vi"].split("|")
        rows = [row(i, t) for i, t in enumerate(zh, 1)]
        groups = [list(range(len(rows)))] if len(rows) > 1 else []
        raw = "\n".join(f"[{i}] {t}" for i, t in enumerate(vi))
        assert _zh_vi.parse_result(raw, rows, False) == vi
        _zh_vi.check_quantities(rows, vi, groups)
        for i, text in enumerate(vi, 1):
            speech = prepare_line(row(i, text), project)
            assert "[" not in speech["speech_text"]
            assert speech["vieneu_silent"] == (text == "[nhạc]")


def test_repeated_invalid_result_is_not_cached(project, monkeypatch, tmp_path):
    monkeypatch.setattr(_base, "TEMP_ROOT", str(tmp_path))
    engine = OpenAICampat(
        text_list=[SrtItem(line=1, text="代码007。")],
        ainame="chatgpt",
        common_target_code="vi",
        common_source_code="zh-cn",
        vieneu_project=project,
    )
    engine.aisendsrt = False
    engine.signal = lambda **kw: None
    engine._exit = lambda: False
    engine._item_task = MagicMock(return_value="[0] Mã 7.")
    with pytest.raises(TranslateSrtError):
        engine.run()
    assert engine._item_task.call_count == 2
    assert not list((tmp_path / "translate_cache").glob("*.txt"))


@pytest.mark.parametrize("ext", ["txt", "srt"])
def test_standalone_dubbing(cfg, project, monkeypatch, ext):
    from videotrans import tts
    from videotrans.configure import config
    from videotrans.task.dubbing import DubbingSrt
    from videotrans.task.taskcfg import TaskCfgTTS

    monkeypatch.setattr(config.params, "vieneu_vi_dialogue", True, raising=False)
    monkeypatch.setattr(config.params, "vieneu_cues", False, raising=False)
    monkeypatch.setattr(config.params, "vieneu_continuous", True, raising=False)
    monkeypatch.setattr(tts, "run", MagicMock())
    path = cfg.target_sub.with_suffix("." + ext)
    path.write_text(
        "Mã 007.\nAI" if ext == "txt" else "1\n00:00:00,000 --> 00:00:01,000\nMã 007.\n", encoding="utf-8"
    )
    task = DubbingSrt(
        cfg=TaskCfgTTS(
            name=str(path),
            noextname="vi",
            voice_role="v",
            target_dir=str(cfg.target_dir),
            cache_folder=str(cfg.cache_folder),
            target_language_code="vi",
            tts_type=tts.VIENEU_TTS,
        )
    )
    task._tts()
    assert "Mã không không bảy." in task.queue_tts[0]["speech_text"]
    assert "Mã 007." in task.queue_tts[0]["text"]
    if ext == "txt":
        assert "ây ai" in task.queue_tts[0]["speech_text"]


def test_public_tags_are_cached_and_fail_closed(monkeypatch):
    import requests

    from videotrans.tts._vieneu_speech import verified_tags

    response = MagicMock()
    response.json.return_value = {"tags": [{"tag": "[cười]"}, {"tag": "[unknown]"}]}
    mock = MagicMock(side_effect=[response, requests.Timeout()])
    monkeypatch.setattr(requests, "get", mock)
    verified_tags.cache_clear()
    try:
        assert verified_tags(1) == {"[cười]"}
        assert verified_tags(1) == {"[cười]"}
        assert not verified_tags(2)
        assert mock.call_count == 2
    finally:
        verified_tags.cache_clear()


def test_long_body_uses_local_dictionary(tmp_path, monkeypatch):
    import httpx

    def cloud(request):
        if request.method == "POST":
            assert json.loads(request.content) == {
                "text": "a" * 1501,
                "voiceId": "v",
                "speed": 1,
                "aiRefine": False,
                "applyPronunciation": False,
            }
            return httpx.Response(
                200, json={"jobId": "a", "status": "completed", "audioUrl": "https://cdn.example/a"}
            )
        return httpx.Response(200, content=b"audio")

    client = httpx.Client(base_url="https://cloud.example/api/v1", transport=httpx.MockTransport(cloud))
    monkeypatch.setattr(_vieneu.httpx, "Client", lambda **kwargs: client)
    engine = _vieneu.VieNeuTTS(queue_tts=[row(1, "Hello")])
    engine.api_key, engine.speed, engine.refine = "fake", 1, False
    target = tmp_path / "speech.wav"
    engine._synthesize(dict(row(1, "Hello"), speech_text="a" * 1501, vieneu_local=True), target)
    assert target.read_bytes() == b"audio"


def test_no_speaker_no_timed_group_and_explicit_narrator(cfg):
    items = [row(1, "Hôm nay"), row(2, "trời đẹp.")]
    params = {"vieneu_vi_dialogue": True}
    separate = prepare_queue(prepare_speech(items, cfg, params), alignment_model="small")
    assert not any("vieneu_group" in it for it in separate)
    params["vieneu_narration"] = True
    together = prepare_queue(prepare_speech(items, cfg, params), alignment_model="small")
    assert together[0]["vieneu_group"] == together[1]["vieneu_group"]


def test_music_writes_silence_without_tts(tmp_path, project):
    item = prepare_line(row(1, "[nhạc]"), project)
    item["filename"] = str(tmp_path / "silence.wav")
    engine = _vieneu.VieNeuTTS(queue_tts=[item])
    engine._synthesize = MagicMock()
    engine._run(item)
    engine._synthesize.assert_not_called()
    with wave.open(item["filename"], "rb") as audio:
        assert audio.getnframes() == audio.getframerate()
        assert not any(audio.readframes(audio.getnframes()))

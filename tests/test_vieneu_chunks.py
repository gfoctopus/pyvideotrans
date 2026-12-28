from types import SimpleNamespace

from videotrans.tts._vieneu_chunks import prepare_queue, subtitle_cuts


def _subtitle(line, text, role="voice-a", gap=0):
    return {
        "line": line, "text": text, "role": role, "filename": f"{line}-hash.wav",
        "start_time": (line - 1) * 1000 + gap, "end_time": line * 1000,
    }


def test_groups_only_adjacent_subtitles_with_the_same_voice_and_changes_context_cache():
    first = _subtitle(1, "Hôm nay")
    second = _subtitle(2, "trời đẹp.")
    third = _subtitle(3, "Đúng vậy.", role="voice-b")
    fourth = _subtitle(4, "Mình đi nhé.", role="voice-b", gap=400)
    original = prepare_queue([first.copy(), second.copy(), third, fourth], alignment_model="small")
    assert original[0]["vieneu_group"] == original[1]["vieneu_group"]
    assert all("vieneu_group" not in item for item in original[2:])

    changed = prepare_queue(
        [first.copy(), {**second, "text": "trời mưa."}], alignment_model="small",
    )
    assert changed[0]["filename"] != original[0]["filename"]
    refined = prepare_queue([first.copy(), second.copy()], refine=True, alignment_model="small")
    assert refined[0]["filename"] != original[0]["filename"]


def test_untimed_narration_preserves_text_and_timed_audio_needs_a_local_model():
    items = [_subtitle(1, "Xin chào."), _subtitle(2, "Hẹn gặp lại.")]
    assert len(prepare_queue([item.copy() for item in items])) == 2
    narration, = prepare_queue(items, untimed=True)
    assert narration["vieneu_narration"]
    assert narration["text"] == "Xin chào.\nHẹn gặp lại."
    assert narration["end_time"] == 2000


def test_cut_is_between_verified_words_and_rejects_ambiguous_alignment():
    texts = ["Chào", "bạn."]
    words = [
        SimpleNamespace(word=" chào", start=0.1, end=0.5, probability=0.95),
        SimpleNamespace(word=" bạn", start=0.7, end=0.9, probability=0.92),
    ]
    assert subtitle_cuts(texts, words, 1000) == [0, 600, 1000]
    assert subtitle_cuts(["Chào", "cậu."], words, 1000) is None
    words[1].start = 0.4
    assert subtitle_cuts(texts, words, 1000) is None


def test_render_group_keeps_every_audio_sample_and_uses_one_request(tmp_path, monkeypatch):
    from pydub import AudioSegment
    from pydub.generators import Sine

    from videotrans.tts._vieneu import VieNeuTTS

    first, second = _subtitle(1, "Chào"), _subtitle(2, "bạn.")
    for item in (first, second):
        item["filename"] = str(tmp_path / item["filename"])

    requests = []
    generated = Sine(440).to_audio_segment(duration=1000).set_frame_rate(48000).set_channels(2)

    def synthesize(self, item, output):
        requests.append(item["text"])
        generated.export(output, format="wav").close()

    words = [
        SimpleNamespace(word=" chào", start=0.1, end=0.5, probability=0.95),
        SimpleNamespace(word=" bạn", start=0.7, end=0.9, probability=0.92),
    ]
    aligner = SimpleNamespace(transcribe=lambda *args, **kwargs: ([SimpleNamespace(words=words)], None))
    monkeypatch.setattr(VieNeuTTS, "_exit", lambda self: False)
    monkeypatch.setattr(VieNeuTTS, "_synthesize", synthesize)
    monkeypatch.setattr(VieNeuTTS, "_read_wav", staticmethod(AudioSegment.from_wav))

    assert VieNeuTTS(queue_tts=[first, second])._render_group([first, second], aligner)
    assert requests == ["Chào bạn."]
    clips = [AudioSegment.from_wav(item["filename"]) for item in (first, second)]
    assert [len(clip) for clip in clips] == [600, 400]
    assert b"".join(clip.raw_data for clip in clips) == generated.raw_data


def test_long_request_polls_one_job_and_downloads_without_api_key(tmp_path, monkeypatch):
    import httpx

    from videotrans.tts import _vieneu

    calls = []

    def cloud(request):
        calls.append((request.method, request.url.path))
        if request.method == "POST":
            assert request.headers["Idempotency-Key"]
            assert b'"aiRefine":true' in request.content
            return httpx.Response(202, json={"jobId": "example", "status": "queued"})
        if request.url.path.endswith("/example"):
            return httpx.Response(200, json={"status": "completed", "audioUrl": "https://cdn.example/audio"})
        assert "Authorization" not in request.headers
        return httpx.Response(200, content=b"example audio")

    client = httpx.Client(base_url="https://cloud.example/api/v1", transport=httpx.MockTransport(cloud))
    monkeypatch.setattr(_vieneu.httpx, "Client", lambda **kwargs: client)
    monkeypatch.setattr(_vieneu, "sleep", lambda seconds: None)
    monkeypatch.setattr(_vieneu.VieNeuTTS, "_exit", lambda self: False)
    item = _subtitle(1, "Xin chào.")
    engine = _vieneu.VieNeuTTS(queue_tts=[item])
    engine.api_key, engine.speed = "test-key", 1.0
    destination = tmp_path / "speech.wav"

    engine._synthesize_long(item["text"], item["role"], True, destination)

    assert calls == [("POST", "/api/v1/tts"), ("GET", "/api/v1/tts/example"), ("GET", "/audio")]
    assert destination.read_bytes() == b"example audio"

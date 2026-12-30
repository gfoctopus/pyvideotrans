import json
from types import SimpleNamespace

import pytest

from videotrans.translator import _vi_review as vi
from videotrans.translator._deepseek import DeepSeek

TIME = "00:00:01,000 --> 00:00:03,000"
BAD = "Mùa hè làm thế này là hợp nhất, canh canh nước nước"
GOOD = "Mùa hè ăn mấy món nhiều nước thế này là hợp nhất."


@pytest.fixture
def review(tmp_path, monkeypatch):
    from videotrans.configure.config import app_cfg

    monkeypatch.setattr(app_cfg, "exec_mode", "cli")
    cfg = SimpleNamespace(target_dir=tmp_path, cache_folder=tmp_path, voice_role="No",
                          name=tmp_path / "movie.mp4", uuid="vi-test", translate_type=5,
                          source_language_code="zh-cn", source_sub=tmp_path / "zh-cn.srt",
                          target_sub=tmp_path / "vi.srt")
    cfg.source_sub.write_text(f"1\n{TIME}\n夏天就适合这样做，汤汤水水\n")
    r = vi.Review(SimpleNamespace(cfg=cfg))
    monkeypatch.setattr(r.engine, "_get_cache", lambda k: None)
    monkeypatch.setattr(r.engine, "_set_cache", lambda *a: None)
    monkeypatch.setattr(r.engine, "aisendsrt", True)
    return r


def response(status="ok", **kw):
    return json.dumps(dict(context="Nấu lẩu", rows=[dict(id=1, status=status, reason="Cần xem lại", **kw)]))


def scripted(review, monkeypatch, *replies):
    stream = iter(replies)
    monkeypatch.setattr(review.engine, "_create_completion", lambda kwargs: SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=next(stream)))]))


def test_repair_and_verify(review, monkeypatch):
    scripted(review, monkeypatch, response(), f"1\n{TIME}\n{BAD}", response("rewrite", vi=GOOD), response())
    review.run()
    assert review.calls == 3 and review.repairs == 1
    assert not review.flags and not review.cfg.target_sub.exists()
    review.approve(review.table())
    assert GOOD in review.cfg.target_sub.read_text()
    with pytest.raises(ValueError):
        review.approve(review.table())


def test_suspicious_source_never_auto_approved(review, monkeypatch):
    heard = []
    monkeypatch.setattr(vi, "listen_again", lambda cfg, row: heard.append(row["line"]) or "前后文")
    scripted(review, monkeypatch, response("source"), f"1\n{TIME}\n{BAD}", response("source"))
    review.run()
    assert heard == [1] and "前后文" in review.flags[1]
    with pytest.raises(ValueError):
        review.approve(review.table())
    assert not review.cfg.target_sub.exists()
    table = review.table()
    table[0][3] = GOOD
    review.approve(table, manual=True)
    assert GOOD in review.cfg.target_sub.read_text()
    assert BAD in (review.path / "draft.srt").read_text()


def test_one_repair_only(review, monkeypatch):
    scripted(review, monkeypatch, response(), f"1\n{TIME}\n{BAD}",
             response("rewrite", vi=GOOD), response("rewrite", vi=BAD))
    review.run()
    assert review.flags and review.repairs == 1
    assert review.table()[0][3] == GOOD


@pytest.mark.parametrize("raw", ["{}", "not json", '{"rows":[]}', response().replace('"id": 1', '"id": 2')])
def test_invalid_audit_blocks_export(review, monkeypatch, raw):
    scripted(review, monkeypatch, response(), f"1\n{TIME}\n{GOOD}", raw)
    with pytest.raises((KeyError, ValueError)):
        review.run()
    assert not review.ready and not review.cfg.target_sub.exists()
    assert (review.path / "draft.srt").exists()
    assert json.loads((review.path / "review.json").read_text())["state"] == "failed"


def test_existing_and_edited(review, monkeypatch):
    existing = review.path / "user.srt"
    existing.write_text(f"1\n{TIME}\n{BAD}")
    scripted(review, monkeypatch, response(), response("rewrite", vi=GOOD), response(), response())
    review.run(existing)
    assert review.flags and review.table()[0][3] == BAD
    table = review.table()
    table[0][3] = GOOD
    review.recheck(table)
    assert not review.flags and review.table()[0][3] == GOOD
    assert BAD in existing.read_text()
    table[0][1] = "fake"
    with pytest.raises(ValueError):
        review.approve(table, manual=True)


def test_overlap():
    a, b = vi.windows(list(range(37)))
    assert a["after"] == [20, 21, 22] and b["before"] == [17, 18, 19]
    assert a["rows"] + b["rows"] == list(range(37))


def test_retimed_input_keeps_source_clock(review, monkeypatch):
    existing = review.path / "aligned.srt"
    existing.write_text(f"1\n{TIME.replace('03,000', '02,900')}\n{GOOD}")
    scripted(review, monkeypatch, response(), response())
    review.run(existing)
    assert review.table()[0][1] == TIME and 1 in review.flags
    existing.write_text(f"2\n{TIME}\n{GOOD}")
    with pytest.raises(ValueError):
        review.run(existing)
    assert not review.ready


def test_inferred_continuation_requires_close_timing_and_no_speaker_conflict():
    first = dict(line=20, text="这是我昨天", speaker_id=None, end_time=900)
    second = dict(line=21, text="在书店买的书。", speaker_id=None, start_time=1000, continues=True)
    assert list(vi.batches([first, second], 1))[0][1] == [[0, 1]]
    for change in (dict(start_time=1800), dict(speaker_id="B"), dict(continues=False)):
        assert len(list(vi.batches([first, dict(second, **change)], 1))) == 2


def test_missing_number_reaches_review_instead_of_forcing_asr_number(review, monkeypatch):
    review.source[0]["text"] = "好6月很，那是"
    scripted(review, monkeypatch, response(), f"1\n{TIME}\nTháng này", response())
    review.run()
    assert review.ready and 1 in review.flags
    with pytest.raises(ValueError):
        review.approve(review.table())


def test_failed_recheck_cannot_use_previous_approval(review, monkeypatch):
    scripted(review, monkeypatch, response(), f"1\n{TIME}\n{GOOD}", response(), "invalid")
    review.run()
    with pytest.raises(ValueError):
        review.recheck(review.table())
    with pytest.raises(ValueError):
        review.approve(review.table(), manual=True)
    assert not review.cfg.target_sub.exists()

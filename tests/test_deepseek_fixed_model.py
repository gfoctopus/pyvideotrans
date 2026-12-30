import json

import pytest

from videotrans.configure._app_params import AppParams
from videotrans.configure._app_settings import AppSettings
from videotrans.translator import DEEPSEEK_INDEX, get_model_list
from videotrans.translator._deepseek import DeepSeek


@pytest.mark.parametrize("config", [AppParams, AppSettings])
def test_legacy_deepseek_model_is_replaced_on_load_and_save(tmp_path, config):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"deepseek_model": "old,custom", "deepseek_key": "dummy"}))
    settings = config(_json_path=str(path))
    assert settings.get("deepseek_model") == "deepseek-flash"
    assert json.loads(path.read_text())["deepseek_model"] == "deepseek-flash"
    settings.save({"deepseek_model": "other", "deepseek_max_token": 8192})
    saved = json.loads(path.read_text())
    assert saved["deepseek_model"] == "deepseek-flash"
    assert saved["deepseek_key"] == "dummy"
    assert saved["deepseek_max_token"] == 8192


def test_deepseek_has_no_model_picker_and_ignores_overrides():
    assert get_model_list(translate_type=DEEPSEEK_INDEX) == (None, "deepseek-flash")
    assert DeepSeek(model_name="custom").model_name == "deepseek-flash"

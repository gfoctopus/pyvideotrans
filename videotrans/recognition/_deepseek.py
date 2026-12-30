import time
from dataclasses import dataclass
from pathlib import Path

import requests

from videotrans.configure.config import params
from videotrans.configure.excepts import SpeechToTextError
from videotrans.recognition._base import BaseRecogn
from videotrans.task.taskcfg import SrtItem


def transcribe_file(path, api_key):
    with Path(path).open("rb") as audio:
        response = requests.post(
            "https://api.deepseek.com/v1/tools/asr",
            headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
            files={"file": (Path(path).name, audio, "audio/wav")},
            timeout=(10, 120),
        )
    response.raise_for_status()
    text = response.json()["text"]
    if not isinstance(text, str):
        raise ValueError("Invalid ASR response")
    return text


@dataclass(repr=False)
class DeepSeekASR(BaseRecogn):
    def __post_init__(self):
        super().__post_init__()
        self.api_key = params.get("deepseek_key")
        self.model_name = ""

    def _exec(self) -> list[SrtItem] | None:
        if self._exit():
            return
        if not self.api_key:
            raise SpeechToTextError("Configure the DeepSeek API key before transcribing.")

        self.signal(text="DeepSeek Speech to Text")
        segments = self.cut_audio()
        for segment in segments:
            if self._exit():
                return
            path = Path(segment["filename"])
            try:
                segment["text"] = transcribe_file(path, self.api_key)
            except requests.HTTPError as exc:
                raise SpeechToTextError(
                    f'DeepSeek ASR failed on segment {segment["line"]} (HTTP {exc.response.status_code}).'
                ) from exc
            except requests.RequestException as exc:
                raise SpeechToTextError(f"DeepSeek ASR request failed: {exc}") from exc
            except (KeyError, ValueError) as exc:
                raise SpeechToTextError("DeepSeek ASR returned an invalid response.") from exc

            self.signal(text=f'{segment["text"]}\n', type="subtitle")
            if self.asr_wait > 0:
                time.sleep(self.asr_wait)

        return segments

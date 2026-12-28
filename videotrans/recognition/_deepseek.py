import time
from dataclasses import dataclass
from pathlib import Path

import requests

from videotrans.configure.config import params
from videotrans.configure.excepts import SpeechToTextError
from videotrans.recognition._base import BaseRecogn
from videotrans.task.taskcfg import SrtItem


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
        url = "https://api.deepseek.com/v1/tools/asr"
        headers = {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}
        for segment in segments:
            if self._exit():
                return
            path = Path(segment["filename"])
            try:
                with path.open("rb") as audio_file:
                    response = requests.post(
                        url,
                        headers=headers,
                        files={"file": (path.name, audio_file, "audio/wav")},
                        timeout=(10, 120),
                    )
                response.raise_for_status()
                segment["text"] = response.json()["text"]
            except requests.HTTPError as exc:
                raise SpeechToTextError(
                    f'DeepSeek ASR failed on segment {segment["line"]} (HTTP {response.status_code}).'
                ) from exc
            except requests.RequestException as exc:
                raise SpeechToTextError(f"DeepSeek ASR request failed: {exc}") from exc
            except (KeyError, ValueError) as exc:
                raise SpeechToTextError("DeepSeek ASR returned an invalid response.") from exc

            self.signal(text=f'{segment["text"]}\n', type="subtitle")
            if self.asr_wait > 0:
                time.sleep(self.asr_wait)

        return segments

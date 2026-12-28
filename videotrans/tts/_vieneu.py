from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from openai import APIStatusError, OpenAI

from videotrans.configure.config import params
from videotrans.configure.constants import VIENEU_API
from videotrans.configure.excepts import StopTask
from videotrans.tts._base import BaseTTS
from videotrans.util.help_misc import vail_file

@dataclass(repr=False)
class VieNeuTTS(BaseTTS):
    def _exec(self):
        api_key = params.get("vieneu_key", "").strip()
        if not api_key:
            raise StopTask("VieNeu Cloud: configure the API key first.")
        self.api_key = api_key
        self.speed = max(0.5, min(3.0, self.get_speed()))
        super()._exec()

    def _run(self, data_item, idx=-1):
        output = Path(data_item["filename"])
        try:
            with (
                TemporaryDirectory(dir=output.parent) as work_dir,
                OpenAI(
                    api_key=self.api_key, base_url=VIENEU_API,
                    timeout=180.0, max_retries=0,
                ) as client,
            ):
                source = Path(work_dir) / "speech.wav"
                normalized = Path(work_dir) / "normalized.wav"
                with client.audio.speech.with_streaming_response.create(
                    model="vieneu-v4",
                    input=data_item["text"],
                    voice=data_item["role"],
                    speed=self.speed,
                    response_format="wav",
                ) as response:
                    response.stream_to_file(source)
                if self._exit():
                    return
                converted = self.convert_to_wav(str(source), str(normalized))
                if not converted or not vail_file(str(normalized)):
                    raise RuntimeError("VieNeu Cloud returned no usable audio.")
                normalized.replace(output)
        except APIStatusError as exc:
            if exc.status_code in (401, 402, 403, 404) or exc.code == "TRIAL_API_DAILY_LIMIT":
                raise StopTask(f"VieNeu Cloud: {exc.message}") from exc
            raise

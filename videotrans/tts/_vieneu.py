from dataclasses import dataclass
from itertools import groupby
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from uuid import uuid4

import httpx
from openai import APIError, APIStatusError, OpenAI
from pydub import AudioSegment

from videotrans.configure.config import logger, params, settings
from videotrans.configure.constants import VIENEU_API
from videotrans.configure.excepts import StopTask
from videotrans.tts._base import BaseTTS
from videotrans.tts._vieneu_chunks import spoken_text, subtitle_cuts
from videotrans.util.help_misc import vail_file


@dataclass(repr=False)
class VieNeuTTS(BaseTTS):
    def _exec(self):
        self.api_key = params.get("vieneu_key", "").strip()
        if not self.api_key:
            raise StopTask("VieNeu Cloud: configure the API key first.")
        self.speed = max(0.5, min(3.0, self.get_speed()))
        self.refine = params.get("vieneu_ai_refine", False)

        self.request_lengths = []
        fallback_groups = 0
        groups = [
            list(items) for key, items in groupby(self.queue_tts, key=lambda item: item.get("vieneu_group"))
            if key
        ]
        pending = [group for group in groups if not all(vail_file(it["filename"]) for it in group)]
        aligner = self._load_aligner(pending[0][0]["vieneu_alignment_model"]) if pending else None
        for group in pending:
            if self._exit():
                return
            if aligner is not None:
                try:
                    if self._render_group(group, aligner):
                        continue
                except StopTask:
                    raise
                except (APIError, httpx.HTTPError):
                    raise
                except Exception as exc:
                    logger.warning("VieNeu group alignment failed: %s", exc)

            fallback_groups += 1
            # A partial group can exist after cancellation or an interrupted cache copy.
            # Replace all its clips together to avoid mixing grouped and individual takes.
            if any(vail_file(it["filename"]) for it in group):
                self._render_individual_group(group)

        super()._exec()
        if "speech_text" in self.queue_tts[0]:
            self.signal(text=f"VieNeu: {len(self.request_lengths)} lần gửi, {sum(self.request_lengths)} ký tự, "
                             f"{fallback_groups}/{len(pending)} nhóm chuyển sang đọc lẻ.")

    def _load_aligner(self, model):
        try:
            from faster_whisper import WhisperModel

            return WhisperModel(model, device="cpu", compute_type="int8")
        except Exception as exc:
            logger.warning("Could not load Faster Whisper for VieNeu: %s", exc)
            self.signal(text="VieNeu: could not load Faster Whisper. Reading by subtitle.")
            return None

    def _render_individual_group(self, group):
        with TemporaryDirectory(dir=Path(group[0]["filename"]).parent) as work_dir:
            staged = []
            for index, item in enumerate(group):
                temp = Path(work_dir) / f"{index}.wav"
                self._run({**item, "filename": str(temp)})
                staged.append(temp)
                if self._exit():
                    return
            for temp, item in zip(staged, group):
                temp.replace(item["filename"])

    def _render_group(self, group, aligner):
        with TemporaryDirectory(dir=Path(group[0]["filename"]).parent) as work_dir:
            source = Path(work_dir) / "speech.wav"
            texts = [spoken_text(it.get("alignment_text", it["text"])) for it in group]
            speech = " ".join(spoken_text(it.get("speech_text", it["text"])) for it in group)
            self._synthesize({**group[0], "text": speech, "speech_text": speech}, source)
            if self._exit():
                return False
            audio = self._read_wav(source)
            segments, _ = aligner.transcribe(
                str(source), language="vi", word_timestamps=True,
                condition_on_previous_text=False, beam_size=3,
            )
            words = []
            for segment in segments:
                if self._exit():
                    return False
                words.extend(segment.words or [])
            cuts = subtitle_cuts(texts, words, len(audio), normalize_digits="speech_text" in group[0])
            if cuts is None:
                self.signal(text=f'VieNeu: reading subtitle {group[0]["line"]} onward individually after uncertain alignment.')
                return False

            frames = [
                round(cut * audio.frame_rate / 1000) for cut in cuts[:-1]
            ] + [int(audio.frame_count())]
            staged = []
            for index, (start, end) in enumerate(zip(frames, frames[1:])):
                clip = Path(work_dir) / f"{index}.wav"
                audio.get_sample_slice(start, end).export(clip, format="wav").close()
                staged.append(clip)
            if self._exit():
                return False
            for clip, item in zip(staged, group):
                clip.replace(item["filename"])
            return True

    @staticmethod
    def _read_wav(source):
        audio = AudioSegment.from_wav(source).set_frame_rate(48000).set_channels(2).set_sample_width(2)
        if not len(audio):
            raise RuntimeError("VieNeu Cloud returned empty audio.")
        if settings.get("dubbing_normalize") and isfinite(audio.max_dBFS):
            audio = audio.apply_gain(-3.0 - audio.max_dBFS)
        return audio

    def _run(self, data_item, idx=-1):
        output = Path(data_item["filename"])
        with TemporaryDirectory(dir=output.parent) as work_dir:
            source = Path(work_dir) / "speech.wav"
            normalized = Path(work_dir) / "normalized.wav"
            if data_item.get("vieneu_silent"):
                duration = max(1, data_item["end_time"] - data_item["start_time"])
                AudioSegment.silent(duration=duration, frame_rate=48000).set_channels(2).export(
                    normalized, format="wav").close()
                normalized.replace(output)
                return
            self._synthesize(data_item, source)
            if self._exit():
                return
            if data_item.get("vieneu_narration") or data_item.get("vieneu_isolated"):
                self._read_wav(source).export(normalized, format="wav").close()
            elif not self.convert_to_wav(str(source), str(normalized)):
                raise RuntimeError("VieNeu Cloud returned no usable audio.")
            if not vail_file(str(normalized)):
                raise RuntimeError("VieNeu Cloud returned no usable audio.")
            normalized.replace(output)

    def _synthesize(self, item, destination):
        refine = item.get("vieneu_refine", self.refine)
        text = "\n".join(spoken_text(line) for line in item.get("speech_text", item["text"]).splitlines() if line.strip())
        if hasattr(self, "request_lengths"):
            self.request_lengths.append(len(text))
        extra = {"aiRefine": refine}
        if item.get("vieneu_local"):
            extra["applyPronunciation"] = False
        try:
            if len(text) > 1500:
                self._synthesize_long(text, item["role"], refine, destination, local=item.get("vieneu_local", False))
                return
            with OpenAI(api_key=self.api_key, base_url=VIENEU_API, timeout=180.0, max_retries=0) as client:
                with client.audio.speech.with_streaming_response.create(
                    model="vieneu-v4", input=text, voice=item["role"], speed=self.speed,
                    response_format="wav", extra_body=extra,
                ) as response:
                    response.stream_to_file(destination)
        except APIStatusError as exc:
            if exc.status_code in (401, 402, 403, 404) or exc.code == "TRIAL_API_DAILY_LIMIT":
                raise StopTask(f"VieNeu Cloud: {exc.message}") from exc
            raise

    def _synthesize_long(self, text, voice, refine, destination, *, local=False):
        with httpx.Client(base_url=VIENEU_API, timeout=60) as client:
            headers = {"Authorization": f"Bearer {self.api_key}"}
            response = client.post(
                "tts", headers={**headers, "Idempotency-Key": str(uuid4())},
                json={"text": text, "voiceId": voice, "speed": self.speed, "aiRefine": refine,
                      **({"applyPronunciation": False} if local else {})},
            )
            if response.status_code in (401, 402, 403, 404) or (
                response.status_code == 429 and "TRIAL_API_DAILY_LIMIT" in response.text
            ):
                raise StopTask(f"VieNeu Cloud: {response.status_code} {response.text}")
            job = response.raise_for_status().json()
            job_id = job["jobId"]
            deadline = monotonic() + 1200
            poll_delay = 3
            while job["status"] in ("queued", "processing"):
                if self._exit():
                    return
                if monotonic() >= deadline:
                    raise TimeoutError(f"VieNeu Cloud job {job_id} is still processing.")
                for _ in range(poll_delay):
                    if self._exit():
                        return
                    sleep(1)
                if self._exit():
                    return
                response = client.get(f"tts/{job_id}", headers=headers)
                if response.status_code in (429, 502, 503, 504):
                    retry_after = response.headers.get("Retry-After", "")
                    poll_delay = min(60, max(3, int(retry_after))) if retry_after.isdecimal() else 5
                    continue
                poll_delay = 3
                job = response.raise_for_status().json()

            if job["status"] != "completed" or not job.get("audioUrl"):
                raise RuntimeError(f"VieNeu Cloud job {job_id} ended with status {job['status']}.")
            if self._exit():
                return
            with client.stream("GET", job["audioUrl"], follow_redirects=True) as audio:
                audio.raise_for_status()
                with destination.open("wb") as output:
                    for data in audio.iter_bytes():
                        if self._exit():
                            return
                        output.write(data)

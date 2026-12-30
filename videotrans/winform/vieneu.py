from pathlib import Path
from uuid import uuid4

from videotrans import tts
from videotrans.configure.config import TEMP_DIR, params
from videotrans.configure.constants import LISTEN_TEXT
from videotrans.util.ListenVoice import ListenVoice
from videotrans.util.help_misc import show_error
from videotrans.winform import get_cls


def openwin():
    window = get_cls("vieneu")()

    def save_key():
        params["vieneu_key"] = window.api_key.text().strip()
        params["vieneu_continuous"] = window.continuous.isChecked()
        params["vieneu_ai_refine"] = window.ai_refine.isChecked()
        params["vieneu_vi_dialogue"] = window.vi_dialogue.isChecked()
        params["vieneu_notes"] = window.notes.text().strip()
        params["vieneu_narration"] = window.narration.isChecked()
        params["vieneu_cues"] = window.cues.isChecked()
        params["vieneu_local"] = window.local.isChecked()
        params.save()

    def save():
        save_key()
        window.close()

    def finished(message):
        window.test_button.setText("Test")
        window.test_button.setEnabled(True)
        window.save_button.setEnabled(True)
        if message != "ok":
            show_error(message)

    def test():
        if not window.api_key.text().strip():
            show_error("VieNeu Cloud: configure the API key first.")
            return
        voice_id = window.voice.currentData()
        if not voice_id:
            show_error("Load the VieNeu Cloud voice catalogue and choose a voice first.")
            return
        save_key()
        text = window.preview_text.text().strip() or LISTEN_TEXT["vi"]
        if params.get("vieneu_vi_dialogue"):
            from videotrans.tts._vieneu_speech import normalize_numbers
            text = normalize_numbers(text)
        window.test_button.setText("Testing...")
        window.test_button.setEnabled(False)
        window.save_button.setEnabled(False)
        worker = ListenVoice(
            parent=window,
            queue_tts=[{
                "text": text,
                "vieneu_local": params.get("vieneu_vi_dialogue") and params.get("vieneu_local"),
                "role": voice_id,
                "filename": str(Path(TEMP_DIR) / f"{uuid4()}-vieneu.wav"),
                "tts_type": tts.VIENEU_TTS,
            }],
            language="vi",
            tts_type=tts.VIENEU_TTS,
        )
        worker.uito.connect(finished)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    window.save_button.clicked.connect(save)
    window.test_button.clicked.connect(test)
    return window

from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton

from videotrans.configure.config import params
from videotrans.util.help_misc import open_url
from videotrans.util.vieneu_voices import get_vieneu_voices


class Ui_vieneu(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("VieNeu Cloud TTS")
        layout = QFormLayout(self)

        developer = QPushButton("Get API Key")
        developer.clicked.connect(lambda: open_url(url="https://www.vieneu.io/#/developer"))
        layout.addRow(developer)

        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addRow("API Key", self.api_key)

        self.continuous = QCheckBox("Read neighboring subtitles together")
        self.continuous.setToolTip("Timed subtitles use an installed multilingual Faster Whisper model to find safe cuts.")
        layout.addRow(self.continuous)
        self.ai_refine = QCheckBox("AI text refinement (extra tokens)")
        layout.addRow(self.ai_refine)

        self.vi_dialogue = QCheckBox("Chinese → Vietnamese dialogue / Vietnamese speech preparation")
        self.vi_dialogue.setToolTip("Use a dedicated prompt for new translations. Preserve existing subtitles.")
        layout.addRow(self.vi_dialogue)
        self.notes = QLineEdit()
        self.notes.setPlaceholderText("A xưng chị, gọi B là em. B xưng em, gọi A là chị.")
        layout.addRow("Translation context", self.notes)
        self.narration = QCheckBox("Single narrator for lines without speaker labels")
        layout.addRow(self.narration)
        self.cues = QCheckBox("Use verified source sounds and project pause cues")
        layout.addRow(self.cues)
        self.local = QCheckBox("Use local pronunciation only (ignore account dictionary)")
        layout.addRow(self.local)
        for widget in (self.notes, self.narration, self.cues, self.local):
            widget.setEnabled(False)
            self.vi_dialogue.toggled.connect(widget.setEnabled)

        self.voice = QComboBox()
        layout.addRow("Voice", self.voice)
        self.preview_text = QLineEdit()
        self.preview_text.setPlaceholderText("Use a line from your video to compare voices")
        layout.addRow("Preview text", self.preview_text)
        self.spoken_preview = QLineEdit()
        self.spoken_preview.setReadOnly(True)
        self.preview_text.textChanged.connect(self.update_preview)
        self.vi_dialogue.toggled.connect(self.update_preview)
        layout.addRow("Reading preview", self.spoken_preview)
        self.voice_status = QLabel()
        layout.addRow(self.voice_status)

        self.save_button = QPushButton("Save")
        self.test_button = QPushButton("Test")
        refresh_button = QPushButton("Refresh Voices")
        refresh_button.clicked.connect(lambda: self.load_voices(refresh=True))
        buttons = QHBoxLayout()
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.test_button)
        buttons.addWidget(refresh_button)
        layout.addRow(buttons)

    def update_preview(self):
        from videotrans.tts._vieneu_speech import normalize_numbers
        text = self.preview_text.text().strip()
        self.spoken_preview.setText(normalize_numbers(text) if self.vi_dialogue.isChecked() else text)

    def update_ui(self):
        self.vi_dialogue.setChecked(params.get("vieneu_vi_dialogue", False))
        self.notes.setText(params.get("vieneu_notes", ""))
        self.narration.setChecked(params.get("vieneu_narration", False))
        self.cues.setChecked(params.get("vieneu_cues", False))
        self.local.setChecked(params.get("vieneu_local", False))
        self.api_key.setText(params.get("vieneu_key", ""))
        self.continuous.setChecked(params.get("vieneu_continuous", True))
        self.ai_refine.setChecked(params.get("vieneu_ai_refine", False))
        self.load_voices()

    def load_voices(self, *, refresh=False):
        try:
            voices = get_vieneu_voices(refresh=refresh)
        except RuntimeError as exc:
            self.voice_status.setText(str(exc))
            return
        selected_voice = self.voice.currentData()
        self.voice.clear()
        for voice_id, name in voices.items():
            self.voice.addItem(f"{name} ({voice_id})", voice_id)
        index = self.voice.findData(selected_voice)
        self.voice.setCurrentIndex(max(0, index))
        self.voice_status.setText(f"{len(voices)} voices")

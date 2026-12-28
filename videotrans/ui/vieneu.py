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

        self.voice = QComboBox()
        layout.addRow("Voice", self.voice)
        self.preview_text = QLineEdit()
        self.preview_text.setPlaceholderText("Use a line from your video to compare voices")
        layout.addRow("Preview text", self.preview_text)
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

    def update_ui(self):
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

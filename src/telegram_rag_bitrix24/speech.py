from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class YandexSpeechKitClient:
    """Transcribes Telegram voice notes encoded as OGG/Opus."""

    endpoint = "https://stt.api.cloud.yandex.net/speech/v1/stt:recognize"

    def __init__(self, api_key: str, language: str = "ru-RU", timeout: int = 45):
        self.api_key = api_key
        self.language = language
        self.timeout = timeout

    def transcribe(self, audio_path: str | Path) -> str:
        params = urlencode({"lang": self.language, "format": "oggopus"})
        request = Request(
            f"{self.endpoint}?{params}",
            data=Path(audio_path).read_bytes(),
            headers={"Authorization": f"Api-Key {self.api_key}", "Content-Type": "audio/ogg; codecs=opus"},
            method="POST",
        )
        with urlopen(request, timeout=self.timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
        text = result.get("result", "").strip()
        if not text:
            raise RuntimeError("SpeechKit returned an empty transcript")
        return text

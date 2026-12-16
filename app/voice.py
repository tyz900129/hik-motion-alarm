# coding=utf-8
"""语音报警：优先使用系统 TTS 播报，异常时退化为提示音。"""
from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

try:
    from PySide6.QtTextToSpeech import QTextToSpeech
except ImportError:  # 缺少 QtTextToSpeech 模块时降级为提示音
    QTextToSpeech = None


class VoiceAlarm(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._tts = None
        self._rate = 0
        if QTextToSpeech is None:
            return
        try:
            try:
                self._tts = QTextToSpeech("sapi", self)
            except Exception:
                self._tts = QTextToSpeech(self)
        except Exception:
            self._tts = None
            return
        try:
            for voice in self._tts.availableVoices():
                locale = voice.locale().name().lower()
                if locale.startswith("zh"):
                    self._tts.setVoice(voice)
                    break
            self._tts.setRate(self._rate)
        except Exception:
            pass

    def set_rate(self, rate: int) -> None:
        self._rate = max(-100, min(100, int(rate)))
        if self._tts is not None:
            try:
                self._tts.setRate(self._rate)
            except Exception:
                pass

    def speak(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        if self._tts is not None:
            try:
                if self._tts.state() == QTextToSpeech.State.Speaking:
                    self._tts.stop()
                self._tts.say(text)
                return
            except Exception:
                pass
        QApplication.beep()
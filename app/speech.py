# coding=utf-8
"""文本转语音，并编码为对讲所需的 G.711 u-law 8k 音频。

使用 Windows 系统语音（System.Speech）合成 8k/16bit/单声道 WAV，
再转换为 u-law，便于通过 ISAPI 双向对讲通道推送到摄像头喇叭。
"""
from __future__ import annotations

import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

_PS_SCRIPT = """param([string]$Text, [string]$Path)
Add-Type -AssemblyName System.Speech
$bits = [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen
$channels = [System.Speech.AudioFormat.AudioChannel]::Mono
$format = New-Object -TypeName System.Speech.AudioFormat.SpeechAudioFormatInfo -ArgumentList 8000, $bits, $channels
$synth = New-Object -TypeName System.Speech.Synthesis.SpeechSynthesizer
try {
    $synth.SetOutputToWaveFile($Path, $format)
    $synth.Speak($Text)
} finally {
    $synth.Dispose()
}
"""

BIAS = 0x84
CLIP = 32635
_ALAW_SEG_END = (0xFF, 0x1FF, 0x3FF, 0x7FF, 0xFFF, 0x1FFF, 0x3FFF, 0x7FFF)


def _linear_to_ulaw(frames: bytes) -> bytes:
    """16bit 线性 PCM 转 G.711 u-law。"""
    if len(frames) % 2:
        frames = frames[:-1]
    out = bytearray(len(frames) // 2)
    for index, (sample,) in enumerate(struct.iter_unpack("<h", frames)):
        sign = 0x80 if sample < 0 else 0
        value = -sample if sample < 0 else sample
        if value > CLIP:
            value = CLIP
        value += BIAS
        exponent = 7
        mask = 0x4000
        while exponent > 0 and not (value & mask):
            exponent -= 1
            mask >>= 1
        mantissa = (value >> (exponent + 3)) & 0x0F
        out[index] = (~(sign | (exponent << 4) | mantissa)) & 0xFF
    return bytes(out)


def _linear_to_alaw(frames: bytes) -> bytes:
    """16bit 线性 PCM 转 G.711 a-law。"""
    if len(frames) % 2:
        frames = frames[:-1]
    out = bytearray(len(frames) // 2)
    for index, (sample,) in enumerate(struct.iter_unpack("<h", frames)):
        if sample >= 0:
            mask = 0xD5
        else:
            mask = 0x55
            sample = -sample - 1
        if sample > 0x7FFF:
            sample = 0x7FFF
        if sample >= 256:
            segment = 8
            for seg, limit in enumerate(_ALAW_SEG_END):
                if sample <= limit:
                    segment = seg
                    break
            if segment >= 8:
                out[index] = 0x7F ^ mask
                continue
            value = (segment << 4) | ((sample >> (segment + 3)) & 0x0F)
        else:
            value = sample >> 4
        out[index] = value ^ mask
    return bytes(out)


def _mono_8k(frames: bytes, channels: int, width: int, rate: int) -> bytes:
    if width != 2:
        raise RuntimeError("语音合成返回的音频不是 16bit，无法转换为对讲音频")
    if channels == 2:
        # 立体声简单混为单声道
        samples = struct.unpack("<" + "h" * (len(frames) // 2), frames)
        mono = bytearray()
        for i in range(0, len(samples) - 1, 2):
            mono += struct.pack("<h", int((samples[i] + samples[i + 1]) / 2))
        frames = bytes(mono)
    if rate != 8000:
        try:
            import audioop  # Python 3.11 可用
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(f"音频采样率为 {rate}，无法重采样到 8k") from exc
        frames, _ = audioop.ratecv(frames, 2, 1, rate, 8000, None)
    return frames


def _encode_g711(pcm: bytes, law: str) -> bytes:
    """优先使用标准库 audioop 编码，缺失时使用内置实现。"""
    try:
        import audioop
    except ImportError:
        audioop = None
    if audioop is not None:
        return audioop.lin2alaw(pcm, 2) if law == "alaw" else audioop.lin2ulaw(pcm, 2)
    return _linear_to_alaw(pcm) if law == "alaw" else _linear_to_ulaw(pcm)


def synthesize_pcm(text: str) -> bytes:
    """把文本合成为 8k/16bit/单声道 PCM。"""
    text = (text or "").strip()
    if not text:
        raise ValueError("播报文本为空")

    workdir = Path(tempfile.mkdtemp(prefix="hik_tts_"))
    wav_path = workdir / "tts.wav"
    script_path = workdir / "tts.ps1"
    script_path.write_text(_PS_SCRIPT, encoding="utf-8-sig")
    try:
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                text,
                str(wav_path),
            ],
            capture_output=True,
            timeout=90,
        )
        if not wav_path.exists() or wav_path.stat().st_size == 0:
            detail = (result.stderr or b"").decode("mbcs", "ignore").strip()
            raise RuntimeError(detail or "语音合成失败，请确认系统已安装中文语音")
        with wave.open(str(wav_path), "rb") as wf:
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    pcm = _mono_8k(frames, channels, width, rate)
    if not pcm:
        raise RuntimeError("语音合成结果为空")
    return pcm


def synthesize_g711(text: str, law: str = "ulaw") -> bytes:
    """合成并编码为 G.711 音频（law 取 ulaw 或 alaw）。"""
    pcm = synthesize_pcm(text)
    name = str(law or "").lower().replace(".", "").replace("-", "")
    return _encode_g711(pcm, "alaw" if "alaw" in name else "ulaw")


def synthesize_ulaw(text: str) -> bytes:
    return synthesize_g711(text, "ulaw")


def synthesize_alaw(text: str) -> bytes:
    return synthesize_g711(text, "alaw")
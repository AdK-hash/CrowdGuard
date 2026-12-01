"""
alerts/sound_alert.py
──────────────────────
Cross-platform alarm sound using pygame (works on Windows, Linux, RPi).
Falls back to winsound beep on Windows if pygame is unavailable.

Non-blocking: plays in a daemon thread.
"""

import logging
import os
import platform
import threading

logger = logging.getLogger(__name__)

# Path to bundled alarm sound (will generate a beep tone if not found)
_SOUND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "sounds")
_ALARM_SOUNDS = {
    "medium":   os.path.join(_SOUND_DIR, "alarm_medium.wav"),
    "high":     os.path.join(_SOUND_DIR, "alarm_high.wav"),
    "critical": os.path.join(_SOUND_DIR, "alarm_critical.wav"),
}


class SoundAlert:
    """Play alarm sounds cross-platform via pygame."""

    def __init__(self):
        self._pygame_ok = False
        self._lock = threading.Lock()
        self._init_pygame()

        # Generate tone files if they don't exist yet
        self._ensure_sounds()

    # ─────────────────────────────────────────────────────────
    def _init_pygame(self) -> None:
        try:
            import pygame
            pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
            self._pygame_ok = True
            logger.info("[Sound] pygame mixer initialised ✓")
        except Exception as e:
            logger.warning(f"[Sound] pygame unavailable ({e}), using fallback.")

    # ─────────────────────────────────────────────────────────
    def _ensure_sounds(self) -> None:
        """Generate simple WAV tone files for each severity if missing."""
        os.makedirs(_SOUND_DIR, exist_ok=True)
        freqs = {"medium": 880, "high": 1046, "critical": 1318}
        for key, freq in freqs.items():
            path = _ALARM_SOUNDS[key]
            if not os.path.exists(path):
                self._generate_tone(path, freq=freq, duration=1.0, repeats=2)

    @staticmethod
    def _generate_tone(path: str, freq: int, duration: float, repeats: int) -> None:
        """Write a simple sine-wave WAV file programmatically."""
        try:
            import numpy as np
            import wave, struct
            sample_rate = 44100
            t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
            tone = (np.sin(2 * np.pi * freq * t) * 32767 * 0.7).astype(np.int16)
            silence = np.zeros(int(sample_rate * 0.15), dtype=np.int16)
            data = np.concatenate([np.concatenate([tone, silence]) for _ in range(repeats)])
            with wave.open(path, "w") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(data.tobytes())
            logger.debug(f"[Sound] Generated tone → {path}")
        except Exception as e:
            logger.warning(f"[Sound] Could not generate tone: {e}")

    # ─────────────────────────────────────────────────────────
    def play(self, severity: str = "high") -> None:
        """Play the alarm for the given severity in a daemon thread."""
        t = threading.Thread(
            target=self._play_sync, args=(severity,), daemon=True
        )
        t.start()

    def _play_sync(self, severity: str) -> None:
        with self._lock:
            sound_path = _ALARM_SOUNDS.get(severity, _ALARM_SOUNDS["high"])

            if self._pygame_ok and os.path.exists(sound_path):
                try:
                    import pygame
                    sound = pygame.mixer.Sound(sound_path)
                    sound.play()
                    # Wait for sound to finish
                    while pygame.mixer.get_busy():
                        pygame.time.wait(50)
                    return
                except Exception as e:
                    logger.warning(f"[Sound] pygame play error: {e}")

            # Fallback: winsound on Windows
            if platform.system() == "Windows":
                try:
                    import winsound
                    freq_map = {"medium": 880, "high": 1046, "critical": 1318}
                    freq = freq_map.get(severity, 1000)
                    for _ in range(3):
                        winsound.Beep(freq, 400)
                except Exception as e:
                    logger.warning(f"[Sound] winsound error: {e}")

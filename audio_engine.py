"""Audio mixing and beat approximation utilities."""

from __future__ import annotations

import json
import math
import random
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple


class AudioEngine:
    def __init__(self, ffmpeg_path: str = "ffmpeg", ffprobe_path: str = "ffprobe") -> None:
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path

    def probe_duration(self, media_path: str) -> float:
        cmd = [
            self.ffprobe_path,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            media_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        payload = json.loads(result.stdout)
        return float(payload["format"]["duration"])

    def estimate_beat_interval(self, audio_path: str) -> float:
        """Simple deterministic beat estimate from duration.

        We avoid ML/AI and use a practical heuristic BPM range 90-140.
        """
        duration = max(self.probe_duration(audio_path), 1.0)
        if duration < 45:
            bpm = 128
        elif duration < 120:
            bpm = 118
        else:
            bpm = 104
        return 60.0 / bpm

    def build_audio_mix_filter(
        self,
        track_count: int,
        normalize: bool = True,
        include_volume_randomness: bool = True,
        rng: Optional[random.Random] = None,
    ) -> str:
        rng = rng or random.Random()
        chain: List[str] = []
        labels: List[str] = []

        for idx in range(track_count):
            vol = 1.0
            if include_volume_randomness:
                vol = rng.choice([0.45, 0.55, 0.65, 0.75, 0.9, 1.0])
            labels.append(f"a{idx}")
            chain.append(f"[{idx}:a]volume={vol}[a{idx}]")

        if track_count == 1:
            mix_label = "a0"
        else:
            chain.append(f"{''.join(f'[{x}]' for x in labels)}amix=inputs={track_count}:normalize=0[mix]")
            mix_label = "mix"

        if normalize:
            chain.append(f"[{mix_label}]loudnorm=I=-16:TP=-1.5:LRA=11[outa]")
        else:
            chain.append(f"[{mix_label}]anull[outa]")

        return ";".join(chain)

    def build_looped_music_input(self, path: str) -> List[str]:
        # -stream_loop -1 allows background music fill for unknown output length.
        return ["-stream_loop", "-1", "-i", path]

    def choose_audio_layers(self, audio_files: List[str], rng: random.Random, max_layers: int = 3) -> List[str]:
        if not audio_files:
            return []
        layers = min(len(audio_files), max_layers)
        return rng.sample(audio_files, k=layers)

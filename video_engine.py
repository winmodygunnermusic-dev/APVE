"""FFmpeg-based deterministic auto video generator engine."""

from __future__ import annotations

import json
import os
import random
import shlex
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

from audio_engine import AudioEngine
from effects import EffectConfig, random_clip_edit_plan, random_video_filters, transition_filter


LogFn = Callable[[str], None]
ProgressFn = Callable[[int], None]


@dataclass
class GenerationSettings:
    mode: str
    video_files: List[str]
    audio_files: List[str]
    output_dir: str
    resolution: str = "426x240"
    bitrate_k: int = 100
    seed: Optional[int] = None
    batch_count: int = 1
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    fast_preset: str = "veryfast"
    effect_config: EffectConfig = field(default_factory=EffectConfig)


class VideoEngine:
    def __init__(self, log_fn: LogFn, progress_fn: ProgressFn) -> None:
        self.log = log_fn
        self.progress = progress_fn
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def _probe_duration(self, ffprobe_path: str, media_path: str) -> float:
        cmd = [
            ffprobe_path,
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

    def _compose_clip_plan(self, settings: GenerationSettings, rng: random.Random) -> List[Dict[str, object]]:
        audio_engine = AudioEngine(settings.ffmpeg_path, settings.ffprobe_path)
        beat = 0.5
        if settings.audio_files:
            try:
                beat = audio_engine.estimate_beat_interval(settings.audio_files[0])
            except Exception:
                beat = 0.5

        candidates = list(settings.video_files)
        rng.shuffle(candidates)
        mode = settings.mode
        if mode == "Auto Promo Mode":
            seg_count = min(max(len(candidates) * 2, 8), 24)
            base_duration = max(0.35, beat * 0.9)
        elif mode == "Auto Montage Mode":
            seg_count = min(max(len(candidates), 6), 20)
            base_duration = max(1.1, beat * 2)
        elif mode == "Auto Remix Mode":
            seg_count = min(max(len(candidates) * 2, 10), 26)
            base_duration = max(0.45, beat)
        elif mode == "Auto Parody Mode":
            seg_count = min(max(len(candidates) * 2, 9), 22)
            base_duration = max(0.55, beat * 1.2)
        else:  # Auto Song Mode
            seg_count = min(max(len(candidates) * 2, 8), 24)
            base_duration = max(0.45, beat)

        plan: List[Dict[str, object]] = []
        for idx in range(seg_count):
            src = rng.choice(candidates)
            try:
                src_duration = self._probe_duration(settings.ffprobe_path, src)
            except Exception:
                src_duration = 3.0

            jitter = rng.uniform(-0.25, 0.35)
            clip_len = max(0.25, base_duration + jitter)
            start_max = max(src_duration - clip_len, 0.01)
            start = rng.uniform(0.0, start_max)
            edit_opts = random_clip_edit_plan(rng, settings.effect_config)
            plan.append(
                {
                    "src": src,
                    "start": round(start, 3),
                    "duration": round(clip_len, 3),
                    "reverse": edit_opts["reverse"],
                    "jump_cut": edit_opts["jump_cut"],
                    "glitch_trim": edit_opts["glitch_trim"],
                }
            )
        return plan

    def _build_filter_complex(self, clip_count: int, settings: GenerationSettings, rng: random.Random) -> str:
        chains: List[str] = []
        out_labels: List[str] = []

        for i in range(clip_count):
            filters = [f"scale={settings.resolution}", "fps=24", "format=yuv420p"]
            filters.extend(random_video_filters(rng, settings.effect_config))
            out_label = f"v{i}"
            chains.append(f"[{i}:v]{','.join(filters)}[{out_label}]")
            out_labels.append(out_label)

        # Sequential xfade chain for smooth transitions.
        current = out_labels[0]
        offset = 0.6
        transition_name = "smooth"
        if settings.mode in ("Auto Promo Mode", "Auto Remix Mode"):
            transition_name = "fast"
        elif settings.mode == "Auto Parody Mode":
            transition_name = "glitch"

        for i in range(1, clip_count):
            out = f"vx{i}"
            trans = transition_filter(transition_name)
            chains.append(
                f"[{current}][{out_labels[i]}]xfade=transition={trans}:duration=0.20:offset={offset:.2f}[{out}]"
            )
            current = out
            offset += 0.9

        chains.append(f"[{current}]trim=duration={max(2.0, offset+0.5):.2f},setpts=PTS-STARTPTS[outv]")
        return ";".join(chains)

    def _run(self, cmd: List[str]) -> None:
        self.log("Running FFmpeg:\n" + " ".join(shlex.quote(c) for c in cmd))
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert proc.stdout is not None
        for line in proc.stdout:
            if self._stopped:
                proc.terminate()
                raise RuntimeError("Generation cancelled by user")
            if "time=" in line or "frame=" in line:
                self.log(line.strip())
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg exited with status {rc}")

    def generate(self, settings: GenerationSettings) -> List[str]:
        os.makedirs(settings.output_dir, exist_ok=True)
        self._stopped = False
        seed = settings.seed if settings.seed is not None else int(time.time())
        rng = random.Random(seed)
        self.log(f"Using random seed: {seed}")

        if not settings.video_files:
            raise ValueError("At least one video file is required")

        output_files: List[str] = []
        for batch_idx in range(settings.batch_count):
            if self._stopped:
                break
            self.progress(int((batch_idx / settings.batch_count) * 100))
            self.log(f"--- Batch {batch_idx+1}/{settings.batch_count} ---")

            clip_plan = self._compose_clip_plan(settings, rng)
            with tempfile.TemporaryDirectory(prefix="auto_promo_") as td:
                temp_video_paths: List[str] = []

                # 1) Produce trimmed clip segments from source files.
                for idx, item in enumerate(clip_plan):
                    src = str(item["src"])
                    start = float(item["start"])
                    duration = float(item["duration"])
                    seg = str(Path(td) / f"clip_{idx:03d}.mp4")
                    vf = "format=yuv420p"
                    if item["reverse"]:
                        vf = "reverse,format=yuv420p"

                    cmd = [
                        settings.ffmpeg_path,
                        "-y",
                        "-ss",
                        f"{start}",
                        "-t",
                        f"{duration}",
                        "-i",
                        src,
                        "-vf",
                        vf,
                        "-an",
                        "-c:v",
                        "libx264",
                        "-preset",
                        settings.fast_preset,
                        "-crf",
                        "30",
                        seg,
                    ]
                    self._run(cmd)
                    temp_video_paths.append(seg)

                # 2) Build final composition with transitions/effects.
                filter_complex = self._build_filter_complex(len(temp_video_paths), settings, rng)
                cmd = [settings.ffmpeg_path, "-y"]
                for p in temp_video_paths:
                    cmd.extend(["-i", p])

                audio_tracks = AudioEngine(settings.ffmpeg_path, settings.ffprobe_path).choose_audio_layers(
                    settings.audio_files, rng
                )
                for a in audio_tracks:
                    cmd.extend(["-i", a])

                inputs_audio_offset = len(temp_video_paths)
                if audio_tracks:
                    from audio_engine import AudioEngine as AE

                    aef = AE(settings.ffmpeg_path, settings.ffprobe_path).build_audio_mix_filter(
                        len(audio_tracks), normalize=True, include_volume_randomness=True, rng=rng
                    )
                    # Re-index audio labels based on all inputs.
                    for idx in range(len(audio_tracks)):
                        aef = aef.replace(f"[{idx}:a]", f"[{inputs_audio_offset+idx}:a]")
                    cmd.extend(["-filter_complex", filter_complex + ";" + aef])
                    cmd.extend(["-map", "[outv]"])
                    cmd.extend(["-map", "[outa]"])
                else:
                    cmd.extend(["-filter_complex", filter_complex])
                    cmd.extend(["-map", "[outv]"])
                    cmd.extend(["-an"])

                ts = time.strftime("%Y%m%d_%H%M%S")
                out_name = f"auto_video_{settings.mode.replace(' ', '_').lower()}_{batch_idx+1}_{ts}.mp4"
                out_path = str(Path(settings.output_dir) / out_name)
                cmd.extend(
                    [
                        "-shortest",
                        "-c:v",
                        "libx264",
                        "-preset",
                        settings.fast_preset,
                        "-b:v",
                        f"{settings.bitrate_k}k",
                        "-pix_fmt",
                        "yuv420p",
                        "-movflags",
                        "+faststart",
                        out_path,
                    ]
                )
                self._run(cmd)
                output_files.append(out_path)
                self.progress(int(((batch_idx + 1) / settings.batch_count) * 100))

        return output_files

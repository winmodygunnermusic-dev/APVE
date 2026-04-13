"""Effect planning helpers for Auto Video Promo Studio.

This module is deterministic/rule-based (no AI) and returns FFmpeg filter snippets
that can be composed in a filter graph.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List


@dataclass
class EffectConfig:
    invert: bool = False
    flash: bool = False
    reverse: bool = False
    speed_change: bool = False
    jump_cuts: bool = False
    fade: bool = False
    mirror: bool = False
    glitch: bool = False


def _flash_expr() -> str:
    # Pulsing luma multiplier that creates a quick flash every ~0.35s.
    return "eq=brightness='0.15*gt(mod(t,0.35),0.30)'"


def _speed_filter(speed_factor: float) -> str:
    # FFmpeg setpts: <1 = faster playback, >1 = slower playback in timebase units.
    return f"setpts={1/speed_factor:.5f}*PTS"


def random_video_filters(rng: random.Random, cfg: EffectConfig) -> List[str]:
    """Builds random/selected FFmpeg video filters based on toggles.

    Returns a list such as ["hflip", "eq=...", "fade=t=in:st=0:d=0.25"].
    """
    filters: List[str] = []

    if cfg.invert and rng.random() < 0.5:
        filters.append("negate")

    if cfg.flash and rng.random() < 0.6:
        filters.append(_flash_expr())

    if cfg.mirror and rng.random() < 0.7:
        filters.append(rng.choice(["hflip", "vflip"]))

    if cfg.speed_change and rng.random() < 0.8:
        speed = rng.choice([0.75, 0.85, 1.15, 1.25, 1.5])
        filters.append(_speed_filter(speed))

    if cfg.fade:
        filters.append("fade=t=in:st=0:d=0.20")
        # Fade out near end uses very small duration to keep promo snappy.
        filters.append("fade=t=out:st=0.80:d=0.20:alpha=0")

    return filters


def random_clip_edit_plan(rng: random.Random, cfg: EffectConfig) -> Dict[str, bool]:
    """Return toggles that influence trimming/reverse decisions."""
    return {
        "reverse": cfg.reverse and rng.random() < 0.35,
        "jump_cut": cfg.jump_cuts and rng.random() < 0.5,
        "glitch_trim": cfg.glitch and rng.random() < 0.5,
    }


def transition_filter(name: str) -> str:
    """Return xfade transition names usable in FFmpeg filter_complex."""
    mapping = {
        "smooth": "fade",
        "fast": "wipeleft",
        "glitch": "pixelize",
    }
    return mapping.get(name, "fade")

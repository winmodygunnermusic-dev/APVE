# Auto Video Promo Studio

Windows-focused Tkinter desktop app for rule-based automated video editing with FFmpeg.

## Files
- `gui.py` – Tkinter interface and background worker wiring.
- `video_engine.py` – edit plan generation + FFmpeg execution.
- `effects.py` – random effect/transition helpers.
- `audio_engine.py` – audio duration probing, beat approximation, and mixing.

## Features implemented
- Multi-video and multi-audio input through file dialogs.
- Five generation modes:
  - Auto Promo Mode
  - Auto Montage Mode
  - Auto Remix Mode
  - Auto Parody Mode
  - Auto Song Mode
- Randomized deterministic (seeded) clip slicing and arrangement.
- Optional effects toggles (invert, flash, reverse, speed, jump/glitch, mirror, fade).
- Audio mixing with multiple tracks and loudness normalization.
- Export settings with defaults: 240p (`426x240`), ~100 kbps, MP4/H.264.
- Batch generation and save/load presets.
- Start/Stop controls, progress bar, and log console.

## Example FFmpeg command patterns

Trim source clip:

```bash
ffmpeg -y -ss 10.2 -t 0.8 -i input.mp4 -vf format=yuv420p -an -c:v libx264 -preset veryfast -crf 30 clip_001.mp4
```

Compose clips with transition chain:

```bash
ffmpeg -y -i clip_001.mp4 -i clip_002.mp4 -filter_complex "[0:v]scale=426x240,fps=24,format=yuv420p[v0];[1:v]scale=426x240,fps=24,format=yuv420p[v1];[v0][v1]xfade=transition=wipeleft:duration=0.20:offset=0.60[vx1];[vx1]trim=duration=2.0,setpts=PTS-STARTPTS[outv]" -map "[outv]" -an out.mp4
```

Mix audio tracks:

```bash
ffmpeg -y -i music.mp3 -i sfx.wav -filter_complex "[0:a]volume=0.75[a0];[1:a]volume=0.55[a1];[a0][a1]amix=inputs=2:normalize=0[mix];[mix]loudnorm=I=-16:TP=-1.5:LRA=11[outa]" -map "[outa]" mix.m4a
```

## Run on Windows 8.1

1. Install Python 3.8+ for Windows and add it to PATH.
2. Install FFmpeg and FFprobe binaries, then add FFmpeg `bin` folder to PATH.
3. Copy project files into one folder.
4. Launch:

```bash
python gui.py
```

5. In the app:
   - Add video clips and audio files.
   - Pick a mode and effect toggles.
   - Keep resolution at `426x240` and bitrate `100` for default output.
   - Click **Start**.

## Notes
- This project is deterministic/rule-based only (no AI editing).
- Drag-and-drop is not enabled by default in standard Tkinter builds on Windows 8.1; use file dialogs.
- If FFmpeg is not found, set full path in GUI (e.g., `C:\ffmpeg\bin\ffmpeg.exe`).

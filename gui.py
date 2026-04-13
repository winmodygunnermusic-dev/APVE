"""Tkinter GUI for Auto Video Promo Studio."""

from __future__ import annotations

import json
import os
import queue
import shutil
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from effects import EffectConfig
from video_engine import GenerationSettings, VideoEngine


VIDEO_TYPES = [("Video files", "*.mp4 *.avi *.mkv *.mov"), ("All files", "*.*")]
AUDIO_TYPES = [("Audio files", "*.mp3 *.wav *.aac *.m4a"), ("All files", "*.*")]


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Auto Video Promo Studio")
        self.geometry("980x720")

        self.video_files: list[str] = []
        self.audio_files: list[str] = []
        self.logs: queue.Queue[str] = queue.Queue()
        self.engine: VideoEngine | None = None
        self.worker: threading.Thread | None = None

        self.mode_var = tk.StringVar(value="Auto Promo Mode")
        self.output_dir_var = tk.StringVar(value=str(Path.cwd() / "outputs"))
        self.ffmpeg_var = tk.StringVar(value="ffmpeg")
        self.ffprobe_var = tk.StringVar(value="ffprobe")
        self.resolution_var = tk.StringVar(value="426x240")
        self.bitrate_var = tk.StringVar(value="100")
        self.seed_var = tk.StringVar(value="")
        self.batch_var = tk.StringVar(value="1")

        self.effect_vars = {
            "invert": tk.BooleanVar(value=True),
            "flash": tk.BooleanVar(value=True),
            "reverse": tk.BooleanVar(value=True),
            "speed_change": tk.BooleanVar(value=True),
            "jump_cuts": tk.BooleanVar(value=True),
            "fade": tk.BooleanVar(value=True),
            "mirror": tk.BooleanVar(value=True),
            "glitch": tk.BooleanVar(value=True),
        }

        self._build_ui()
        self.after(120, self._drain_logs)

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=10)
        root.pack(fill=tk.BOTH, expand=True)

        file_frame = ttk.LabelFrame(root, text="File Selection")
        file_frame.pack(fill=tk.X, pady=4)

        ttk.Button(file_frame, text="Add Videos", command=self.add_videos).grid(row=0, column=0, padx=4, pady=4)
        ttk.Button(file_frame, text="Add Audio", command=self.add_audio).grid(row=0, column=1, padx=4, pady=4)
        ttk.Button(file_frame, text="Clear", command=self.clear_files).grid(row=0, column=2, padx=4, pady=4)

        self.file_list = tk.Listbox(file_frame, height=7)
        self.file_list.grid(row=1, column=0, columnspan=6, sticky="nsew", padx=4, pady=4)
        file_frame.columnconfigure(5, weight=1)

        mode_frame = ttk.LabelFrame(root, text="Mode & Output")
        mode_frame.pack(fill=tk.X, pady=4)

        ttk.Label(mode_frame, text="Mode:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(
            mode_frame,
            textvariable=self.mode_var,
            values=[
                "Auto Promo Mode",
                "Auto Montage Mode",
                "Auto Remix Mode",
                "Auto Parody Mode",
                "Auto Song Mode",
            ],
            state="readonly",
            width=20,
        ).grid(row=0, column=1, padx=6)

        ttk.Label(mode_frame, text="Resolution:").grid(row=0, column=2)
        ttk.Combobox(mode_frame, textvariable=self.resolution_var, values=["426x240", "640x360", "854x480"], width=10).grid(
            row=0, column=3
        )
        ttk.Label(mode_frame, text="Bitrate (k):").grid(row=0, column=4)
        ttk.Entry(mode_frame, textvariable=self.bitrate_var, width=8).grid(row=0, column=5)

        ttk.Label(mode_frame, text="Seed:").grid(row=1, column=0)
        ttk.Entry(mode_frame, textvariable=self.seed_var, width=12).grid(row=1, column=1)
        ttk.Label(mode_frame, text="Batch:").grid(row=1, column=2)
        ttk.Entry(mode_frame, textvariable=self.batch_var, width=8).grid(row=1, column=3)

        ttk.Label(mode_frame, text="Output Dir:").grid(row=2, column=0, sticky="w")
        ttk.Entry(mode_frame, textvariable=self.output_dir_var, width=60).grid(row=2, column=1, columnspan=4, sticky="ew", padx=4)
        ttk.Button(mode_frame, text="Browse", command=self.pick_output).grid(row=2, column=5)

        ff_frame = ttk.LabelFrame(root, text="FFmpeg Paths")
        ff_frame.pack(fill=tk.X, pady=4)
        ttk.Label(ff_frame, text="ffmpeg:").grid(row=0, column=0)
        ttk.Entry(ff_frame, textvariable=self.ffmpeg_var, width=45).grid(row=0, column=1, padx=4)
        ttk.Label(ff_frame, text="ffprobe:").grid(row=0, column=2)
        ttk.Entry(ff_frame, textvariable=self.ffprobe_var, width=45).grid(row=0, column=3, padx=4)

        eff = ttk.LabelFrame(root, text="Effects")
        eff.pack(fill=tk.X, pady=4)
        col = 0
        for key, var in self.effect_vars.items():
            ttk.Checkbutton(eff, text=key.replace("_", " ").title(), variable=var).grid(row=0, column=col, padx=4)
            col += 1

        controls = ttk.Frame(root)
        controls.pack(fill=tk.X, pady=6)
        ttk.Button(controls, text="Start", command=self.start_generation).pack(side=tk.LEFT, padx=4)
        ttk.Button(controls, text="Stop", command=self.stop_generation).pack(side=tk.LEFT, padx=4)
        ttk.Button(controls, text="Save Preset", command=self.save_preset).pack(side=tk.LEFT, padx=4)
        ttk.Button(controls, text="Load Preset", command=self.load_preset).pack(side=tk.LEFT, padx=4)

        self.progress = ttk.Progressbar(root, maximum=100)
        self.progress.pack(fill=tk.X, pady=4)

        self.console = tk.Text(root, height=14)
        self.console.pack(fill=tk.BOTH, expand=True)

    def _log(self, msg: str) -> None:
        self.logs.put(msg)

    def _progress(self, value: int) -> None:
        self.logs.put(f"__PROGRESS__:{value}")

    def _drain_logs(self) -> None:
        while not self.logs.empty():
            msg = self.logs.get_nowait()
            if msg.startswith("__PROGRESS__:"):
                self.progress["value"] = int(msg.split(":", 1)[1])
                continue
            self.console.insert(tk.END, msg + "\n")
            self.console.see(tk.END)
        self.after(120, self._drain_logs)

    def add_videos(self) -> None:
        files = filedialog.askopenfilenames(title="Select video clips", filetypes=VIDEO_TYPES)
        self.video_files.extend(files)
        self.refresh_file_list()

    def add_audio(self) -> None:
        files = filedialog.askopenfilenames(title="Select audio files", filetypes=AUDIO_TYPES)
        self.audio_files.extend(files)
        self.refresh_file_list()

    def clear_files(self) -> None:
        self.video_files.clear()
        self.audio_files.clear()
        self.refresh_file_list()

    def refresh_file_list(self) -> None:
        self.file_list.delete(0, tk.END)
        for v in self.video_files:
            self.file_list.insert(tk.END, f"[VIDEO] {v}")
        for a in self.audio_files:
            self.file_list.insert(tk.END, f"[AUDIO] {a}")

    def pick_output(self) -> None:
        directory = filedialog.askdirectory(title="Output directory")
        if directory:
            self.output_dir_var.set(directory)

    def _parse_settings(self) -> GenerationSettings:
        seed = int(self.seed_var.get()) if self.seed_var.get().strip() else None
        batch = max(1, int(self.batch_var.get()))
        bitrate = max(50, int(self.bitrate_var.get()))

        cfg = EffectConfig(**{k: v.get() for k, v in self.effect_vars.items()})
        return GenerationSettings(
            mode=self.mode_var.get(),
            video_files=list(dict.fromkeys(self.video_files)),
            audio_files=list(dict.fromkeys(self.audio_files)),
            output_dir=self.output_dir_var.get(),
            resolution=self.resolution_var.get(),
            bitrate_k=bitrate,
            seed=seed,
            batch_count=batch,
            ffmpeg_path=self.ffmpeg_var.get().strip() or "ffmpeg",
            ffprobe_path=self.ffprobe_var.get().strip() or "ffprobe",
            effect_config=cfg,
        )

    def start_generation(self) -> None:
        if self.worker and self.worker.is_alive():
            messagebox.showwarning("Busy", "Generation already running")
            return

        ffmpeg_bin = self.ffmpeg_var.get().strip() or "ffmpeg"
        if shutil.which(ffmpeg_bin) is None and not os.path.exists(ffmpeg_bin):
            messagebox.showerror("FFmpeg missing", "FFmpeg was not found. Set a valid path first.")
            return

        try:
            settings = self._parse_settings()
        except Exception as exc:
            messagebox.showerror("Invalid settings", str(exc))
            return

        self.engine = VideoEngine(self._log, self._progress)

        def worker_fn() -> None:
            assert self.engine is not None
            try:
                files = self.engine.generate(settings)
                self._log("Done. Outputs:")
                for f in files:
                    self._log(f"  {f}")
            except Exception as exc:
                self._log(f"ERROR: {exc}")

        self.worker = threading.Thread(target=worker_fn, daemon=True)
        self.worker.start()

    def stop_generation(self) -> None:
        if self.engine:
            self.engine.stop()
            self._log("Stop requested...")

    def save_preset(self) -> None:
        path = filedialog.asksaveasfilename(title="Save preset", defaultextension=".json", filetypes=[("JSON", "*.json")])
        if not path:
            return
        data = {
            "mode": self.mode_var.get(),
            "resolution": self.resolution_var.get(),
            "bitrate": self.bitrate_var.get(),
            "seed": self.seed_var.get(),
            "batch": self.batch_var.get(),
            "ffmpeg": self.ffmpeg_var.get(),
            "ffprobe": self.ffprobe_var.get(),
            "effects": {k: v.get() for k, v in self.effect_vars.items()},
        }
        Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")
        self._log(f"Preset saved: {path}")

    def load_preset(self) -> None:
        path = filedialog.askopenfilename(title="Load preset", filetypes=[("JSON", "*.json")])
        if not path:
            return
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.mode_var.set(data.get("mode", self.mode_var.get()))
        self.resolution_var.set(data.get("resolution", self.resolution_var.get()))
        self.bitrate_var.set(str(data.get("bitrate", self.bitrate_var.get())))
        self.seed_var.set(str(data.get("seed", self.seed_var.get())))
        self.batch_var.set(str(data.get("batch", self.batch_var.get())))
        self.ffmpeg_var.set(data.get("ffmpeg", self.ffmpeg_var.get()))
        self.ffprobe_var.set(data.get("ffprobe", self.ffprobe_var.get()))
        for k, v in data.get("effects", {}).items():
            if k in self.effect_vars:
                self.effect_vars[k].set(bool(v))
        self._log(f"Preset loaded: {path}")


if __name__ == "__main__":
    app = App()
    app.mainloop()

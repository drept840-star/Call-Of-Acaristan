"""RPE6 Engine & Starter Project Exporter App.

Usage:
    python rpe6_exporter.py                                         # Open desktop Exporter App
    python rpe6_exporter.py --cli --name "My Game" --out "D:/MyGame" --template 3d_fps
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import threading

if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

from tools.rpe6_export_core import (  # noqa: E402
    KITS,
    TEMPLATES,
    ExportOptions,
    ExportResult,
    export_project,
    find_python_exe,
    resolve_payload_root,
    sanitize_folder_name,
)
from tools.rpe6_templates import render_ai_prompt  # noqa: E402


def _find_icon() -> Path | None:
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "rpe6_exporter.ico")
    candidates.append(ROOT / "assets" / "rpe6_exporter.ico")
    for p in candidates:
        if p.is_file():
            return p
    return None


def _default_output_parent() -> Path:
    if getattr(sys, "frozen", False):
        desktop = Path.home() / "Desktop"
        return desktop if desktop.is_dir() else ROOT
    return ROOT.parent


def _write_crash_log() -> Path | None:
    import traceback

    candidates = [ROOT / "crash_rpe6_exporter.txt"]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "RPE6Exporter" / "crash_rpe6_exporter.txt")
    for path in candidates:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                traceback.print_exc(file=fh)
            return path
        except OSError:
            continue
    return None


def _show_fatal_dialog(exc: BaseException, log_path: Path | None) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        msg = f"RPE6 Exporter encountered an error:\n\n{type(exc).__name__}: {exc}"
        if log_path is not None:
            msg += f"\n\nCrash log saved to:\n{log_path}"
        ctypes.windll.user32.MessageBoxW(0, msg, "RPE6 Exporter Error", 0x10)
    except Exception:
        pass

THEME = {
    "app":          "#090d0b",
    "header":       "#0d1410",
    "panel":        "#111914",
    "panel_alt":    "#141e18",
    "button":       "#17231b",
    "button_hover": "#22352a",
    "border":       "#24342a",
    "border_hot":   "#3f7053",
    "text":         "#e7f4eb",
    "muted":        "#83948a",
    "dim":          "#4d5e54",
    "accent":       "#44ff9a",
    "accent_dark":  "#123523",
    "accent_hover": "#1d4c32",
    "cyan":         "#6ec8ff",
    "on_accent":    "#06110a",
    "danger":       "#ff6b66",
    "warn":         "#ffc45c",
}


def _run_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog

    class RPE6ExporterApp(tk.Tk):
        def __init__(self) -> None:
            super().__init__()
            self.title("RPE6 // Standalone Engine Exporter")
            self.minsize(920, 620)
            self.geometry("1040x680")
            self.configure(bg=THEME["app"])

            mono = {"win32": "Cascadia Mono", "darwin": "SF Mono"}.get(sys.platform, "DejaVu Sans Mono")
            ui = {"win32": "Segoe UI", "darwin": "SF Pro Display"}.get(sys.platform, "DejaVu Sans")
            self.font_title = (mono, 18, "bold")
            self.font_sec = (mono, 10, "bold")
            self.font_mono = (mono, 10)
            self.font_btn = (mono, 9, "bold")
            self.font_ui = (ui, 9)
            self.font_small = (ui, 8)

            self._busy = False
            self._last_result: ExportResult | None = None
            self._base_parent = _default_output_parent()

            self.name_var = tk.StringVar(value="My New Game")
            self.dir_var = tk.StringVar(value=str(self._base_parent / "My_New_Game"))
            self._custom_dir = False
            self.template_var = tk.StringVar(value="3d_fps")
            self.overwrite_var = tk.BooleanVar(value=False)
            self.verify_var = tk.BooleanVar(value=True)
            self.kit_vars: dict[str, tk.BooleanVar] = {
                key: tk.BooleanVar(value=default) for key, _lbl, _desc, default in KITS
            }
            self.name_var.trace_add("write", self._sync_default_dir)

            self._build_header()
            self._build_main()
            self._build_footer()
            self.rowconfigure(1, weight=1)
            self.columnconfigure(0, weight=1)
            self._apply_window_icon()
            self.after(10, self._enable_dark_titlebar)

        def _apply_window_icon(self) -> None:
            ico = _find_icon()
            if ico is not None:
                try:
                    self.iconbitmap(str(ico))
                except Exception:
                    pass

        def _enable_dark_titlebar(self) -> None:
            if sys.platform != "win32":
                return
            try:
                import ctypes
                self.update_idletasks()
                hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
                enabled = ctypes.c_int(1)
                for attr in (20, 19):
                    if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        hwnd, attr, ctypes.byref(enabled), ctypes.sizeof(enabled)
                    ) == 0:
                        break
            except Exception:
                pass

        def _sync_default_dir(self, *_args) -> None:
            if not self._custom_dir:
                folder = sanitize_folder_name(self.name_var.get())
                self.dir_var.set(str(self._base_parent / folder))

        def _flat_btn(self, parent, text, cmd, fg=None, bg=None, hover=None, width=None):
            fg = fg or THEME["text"]
            bg = bg or THEME["button"]
            hover = hover or THEME["button_hover"]
            btn = tk.Button(
                parent, text=text, command=cmd, font=self.font_btn, width=width,
                bd=0, relief="flat", highlightthickness=1,
                highlightbackground=THEME["border"], highlightcolor=THEME["accent"],
                bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
                padx=12, pady=7, cursor="hand2", takefocus=0,
            )
            btn.bind("<Enter>", lambda _e: btn.configure(bg=hover, highlightbackground=THEME["border_hot"]) if btn["state"] != "disabled" else None)
            btn.bind("<Leave>", lambda _e: btn.configure(bg=bg, highlightbackground=THEME["border"]) if btn["state"] != "disabled" else None)
            return btn

        def _build_header(self) -> None:
            head = tk.Frame(self, bg=THEME["header"])
            head.grid(row=0, column=0, sticky="ew")
            head.columnconfigure(0, weight=1)
            tk.Frame(head, bg=THEME["accent"], height=3).grid(row=0, column=0, sticky="ew")
            box = tk.Frame(head, bg=THEME["header"])
            box.grid(row=1, column=0, sticky="ew", padx=16, pady=(12, 10))
            tk.Label(
                box, text="RPE6 ENGINE  /  NEW GAME PROJECT GENERATOR",
                bg=THEME["header"], fg=THEME["cyan"], font=self.font_small,
            ).pack(anchor="w")
            tk.Label(
                box, text="RPE6 STANDALONE EXPORTER",
                bg=THEME["header"], fg=THEME["text"], font=self.font_title,
            ).pack(anchor="w", pady=(1, 0))
            tk.Label(
                box, text="Pack a clean, standalone RPE6 engine folder + playable starter game + AI manual to hand to any AI Agent.",
                bg=THEME["header"], fg=THEME["muted"], font=self.font_ui,
            ).pack(anchor="w")
            tk.Frame(head, bg=THEME["border"], height=1).grid(row=2, column=0, sticky="ew")

        def _build_main(self) -> None:
            main = tk.Frame(self, bg=THEME["app"])
            main.grid(row=1, column=0, sticky="nsew", padx=14, pady=12)
            main.columnconfigure(0, weight=5)
            main.columnconfigure(1, weight=4)
            main.rowconfigure(0, weight=1)

            left = tk.Frame(main, bg=THEME["panel"], highlightthickness=1, highlightbackground=THEME["border"])
            left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
            left.columnconfigure(0, weight=1)

            # Project identity
            sec1 = tk.Frame(left, bg=THEME["panel"])
            sec1.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))
            sec1.columnconfigure(1, weight=1)
            tk.Label(sec1, text="◆  01 // PROJECT SETUP", bg=THEME["panel"], fg=THEME["cyan"], font=self.font_sec).grid(
                row=0, column=0, columnspan=3, sticky="w", pady=(0, 8)
            )
            tk.Label(sec1, text="Game Name", bg=THEME["panel"], fg=THEME["muted"], font=self.font_ui).grid(
                row=1, column=0, sticky="w", padx=(0, 10), pady=4
            )
            tk.Entry(
                sec1, textvariable=self.name_var, font=self.font_mono,
                bg=THEME["button"], fg=THEME["text"], relief="flat",
                insertbackground=THEME["accent"], highlightthickness=1,
                highlightbackground=THEME["border"], highlightcolor=THEME["accent"],
            ).grid(row=1, column=1, columnspan=2, sticky="ew", ipady=4, pady=4)

            tk.Label(sec1, text="Save Folder", bg=THEME["panel"], fg=THEME["muted"], font=self.font_ui).grid(
                row=2, column=0, sticky="w", padx=(0, 10), pady=4
            )
            dir_entry = tk.Entry(
                sec1, textvariable=self.dir_var, font=self.font_mono,
                bg=THEME["button"], fg=THEME["text"], relief="flat",
                insertbackground=THEME["accent"], highlightthickness=1,
                highlightbackground=THEME["border"], highlightcolor=THEME["accent"],
            )
            dir_entry.grid(row=2, column=1, sticky="ew", ipady=4, pady=4, padx=(0, 6))
            dir_entry.bind("<KeyPress>", lambda _e: setattr(self, "_custom_dir", True))
            self._flat_btn(sec1, "BROWSE...", self._browse_dir, fg=THEME["cyan"]).grid(row=2, column=2, pady=4)

            # Template picker
            sec2 = tk.Frame(left, bg=THEME["panel"])
            sec2.grid(row=1, column=0, sticky="ew", padx=14, pady=(8, 6))
            tk.Label(sec2, text="◆  02 // STARTER GAME TEMPLATE", bg=THEME["panel"], fg=THEME["cyan"], font=self.font_sec).pack(
                anchor="w", pady=(0, 6)
            )
            for key, label, desc in TEMPLATES:
                row = tk.Frame(sec2, bg=THEME["panel_alt"], highlightthickness=1, highlightbackground=THEME["border"])
                row.pack(fill="x", pady=2)
                rb = tk.Radiobutton(
                    row, text=label, variable=self.template_var, value=key,
                    bg=THEME["panel_alt"], fg=THEME["accent"], selectcolor=THEME["app"],
                    activebackground=THEME["panel_alt"], activeforeground=THEME["accent"],
                    font=self.font_btn, anchor="w", cursor="hand2",
                )
                rb.pack(anchor="w", padx=8, pady=(4, 0))
                tk.Label(row, text="   " + desc, bg=THEME["panel_alt"], fg=THEME["muted"], font=self.font_small).pack(
                    anchor="w", padx=14, pady=(0, 5)
                )

            # Optional kits
            sec3 = tk.Frame(left, bg=THEME["panel"])
            sec3.grid(row=2, column=0, sticky="ew", padx=14, pady=(8, 10))
            tk.Label(sec3, text="◆  03 // ENGINE TOYS TO INCLUDE", bg=THEME["panel"], fg=THEME["cyan"], font=self.font_sec).pack(
                anchor="w", pady=(0, 4)
            )
            for key, label, desc, _default in KITS:
                cb = tk.Checkbutton(
                    sec3, text=f"{label}  —  {desc}", variable=self.kit_vars[key],
                    bg=THEME["panel"], fg=THEME["text"], selectcolor=THEME["app"],
                    activebackground=THEME["panel"], activeforeground=THEME["accent"],
                    font=self.font_ui, anchor="w", cursor="hand2",
                )
                cb.pack(anchor="w", pady=1)

            opts_row = tk.Frame(left, bg=THEME["panel"])
            opts_row.grid(row=3, column=0, sticky="ew", padx=14, pady=(2, 12))
            tk.Checkbutton(
                opts_row, text="Auto-test exported game (verify.py)", variable=self.verify_var,
                bg=THEME["panel"], fg=THEME["muted"], selectcolor=THEME["app"],
                activebackground=THEME["panel"], activeforeground=THEME["text"], font=self.font_small,
            ).pack(side="left", padx=(0, 14))
            tk.Checkbutton(
                opts_row, text="Overwrite if folder exists", variable=self.overwrite_var,
                bg=THEME["panel"], fg=THEME["warn"], selectcolor=THEME["app"],
                activebackground=THEME["panel"], activeforeground=THEME["warn"], font=self.font_small,
            ).pack(side="left")

            # Right column: Export actions + Live log
            right = tk.Frame(main, bg=THEME["panel"], highlightthickness=1, highlightbackground=THEME["border"])
            right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
            right.rowconfigure(2, weight=1)
            right.columnconfigure(0, weight=1)

            tk.Label(right, text="◆  04 // EXPORT & VERIFY LOG", bg=THEME["panel"], fg=THEME["cyan"], font=self.font_sec).grid(
                row=0, column=0, sticky="w", padx=14, pady=(12, 8)
            )

            self.export_btn = self._flat_btn(
                right, "▶  EXPORT NEW GAME PROJECT", self._start_export,
                fg=THEME["on_accent"], bg=THEME["accent"], hover="#72ffb3",
            )
            self.export_btn.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 10))

            self.log_box = tk.Text(
                right, bg=THEME["app"], fg=THEME["text"], font=self.font_mono,
                bd=0, relief="flat", highlightthickness=1, highlightbackground=THEME["border"],
                wrap="word", state="disabled", padx=10, pady=8,
            )
            self.log_box.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 10))

            act = tk.Frame(right, bg=THEME["panel"])
            act.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 12))
            act.columnconfigure(0, weight=1)
            act.columnconfigure(1, weight=1)
            act.columnconfigure(2, weight=1)

            self.play_btn = self._flat_btn(act, "▶ PLAY GAME", self._play_exported, fg=THEME["accent"])
            self.play_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))
            self.open_btn = self._flat_btn(act, "OPEN FOLDER", self._open_folder, fg=THEME["cyan"])
            self.open_btn.grid(row=0, column=1, sticky="ew", padx=4)
            self.copy_btn = self._flat_btn(act, "COPY AI PROMPT", self._copy_ai_prompt, fg=THEME["warn"])
            self.copy_btn.grid(row=0, column=2, sticky="ew", padx=(4, 0))
            self._set_post_buttons(False)

            self._append_log("Ready. Choose a Game Name, pick your starter template & toys, then click EXPORT.")

        def _build_footer(self) -> None:
            foot = tk.Frame(self, bg=THEME["header"])
            foot.grid(row=2, column=0, sticky="ew")
            tk.Frame(foot, bg=THEME["border"], height=1).pack(fill="x")
            self.status_lbl = tk.Label(
                foot, text="●  Call of Acaristan source stays 100% untouched.",
                bg=THEME["header"], fg=THEME["muted"], font=self.font_ui, anchor="w", padx=14, pady=8,
            )
            self.status_lbl.pack(fill="x")

        def _set_post_buttons(self, enabled: bool) -> None:
            st = "normal" if enabled else "disabled"
            for btn in (self.play_btn, self.open_btn, self.copy_btn):
                btn.configure(state=st)

        def _append_log(self, text: str) -> None:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", text + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        def _set_status(self, text: str, col: str = THEME["muted"]) -> None:
            self.status_lbl.configure(text=text, fg=col)

        def _browse_dir(self) -> None:
            picked = filedialog.askdirectory(initialdir=str(self._base_parent), title="Choose folder for your new RPE6 game")
            if picked:
                self._base_parent = Path(picked)
                self._custom_dir = False
                self._sync_default_dir()

        def _start_export(self) -> None:
            if self._busy:
                return
            self._busy = True
            self.export_btn.configure(state="disabled", text="EXPORTING...")
            self._set_post_buttons(False)
            self.log_box.configure(state="normal")
            self.log_box.delete("1.0", "end")
            self.log_box.configure(state="disabled")
            self._set_status("●  Exporting standalone RPE6 project...", THEME["cyan"])

            opts = ExportOptions(
                project_name=self.name_var.get().strip() or "My RPE6 Game",
                output_dir=Path(self.dir_var.get().strip()),
                template=self.template_var.get(),
                include_pacer=self.kit_vars["pacer"].get(),
                include_fire=self.kit_vars["fire"].get(),
                include_ragdoll=self.kit_vars["ragdoll"].get(),
                include_textures=self.kit_vars["textures"].get(),
                include_fonts=self.kit_vars["fonts"].get(),
                include_net=self.kit_vars["net"].get(),
                overwrite=self.overwrite_var.get(),
                run_verify=self.verify_var.get(),
            )

            def worker() -> None:
                res = export_project(opts, repo_root=resolve_payload_root(), progress_cb=lambda m: self.after(0, self._append_log, m))
                self.after(0, self._finish_export, res)

            threading.Thread(target=worker, daemon=True).start()

        def _finish_export(self, res: ExportResult) -> None:
            self._busy = False
            self._last_result = res
            self.export_btn.configure(state="normal", text="▶  EXPORT NEW GAME PROJECT")
            if res.ok:
                self._set_post_buttons(True)
                self._set_status(f"◆  SUCCESS: {res.files_written} files exported to {res.output_dir}", THEME["accent"])
            else:
                self._append_log("\nERROR: " + res.error)
                self._set_status("×  " + res.error.splitlines()[0], THEME["danger"])

        def _play_exported(self) -> None:
            if not self._last_result or not self._last_result.ok:
                return
            out = self._last_result.output_dir
            py_cmd = find_python_exe(ROOT)
            if not py_cmd:
                self._set_status("×  Python was not found on PATH to launch play.py.", THEME["danger"])
                return
            subprocess.Popen([*py_cmd, str(out / "play.py")], cwd=str(out))
            self._set_status(f"▶  Launched starter game from {out}", THEME["accent"])

        def _open_folder(self) -> None:
            if not self._last_result or not self._last_result.ok:
                return
            out = self._last_result.output_dir
            if sys.platform == "win32":
                os.startfile(str(out))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(out)])
            else:
                subprocess.Popen(["xdg-open", str(out)])

        def _copy_ai_prompt(self) -> None:
            if not self._last_result or not self._last_result.ok:
                return
            prompt = render_ai_prompt(self.name_var.get().strip() or "My RPE6 Game", self._last_result.output_dir)
            self.clipboard_clear()
            self.clipboard_append(prompt)
            self._set_status("◆  Copied ready-to-paste AI Agent starter prompt to clipboard!", THEME["warn"])

    app = RPE6ExporterApp()
    app.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="RPE6 Standalone Engine & Starter Project Exporter")
    ap.add_argument("--cli", action="store_true", help="Run headlessly from the command line (no GUI)")
    ap.add_argument("--name", default="My RPE6 Game", help="New game title")
    ap.add_argument("--out", default="", help="Destination folder path")
    ap.add_argument("--template", default="3d_fps", choices=[t[0] for t in TEMPLATES])
    ap.add_argument("--with-net", action="store_true", help="Include Online/LAN multiplayer netcode")
    ap.add_argument("--no-textures", action="store_true", help="Skip 3D pixel textures")
    ap.add_argument("--no-fonts", action="store_true", help="Skip pixel fonts")
    ap.add_argument("--no-verify", action="store_true", help="Skip running verify.py after export")
    ap.add_argument("--overwrite", action="store_true", help="Overwrite destination folder if non-empty")
    ap.add_argument("--check-gui", action="store_true", help="Verify tkinter & window icon inside the bundle and exit")
    args = ap.parse_args(argv)

    if args.check_gui:
        import tkinter as tk
        from tkinter import filedialog  # noqa: F401
        root = tk.Tk()
        root.withdraw()
        root.update_idletasks()
        root.destroy()
        print("GUI_CHECK: OK")
        return 0

    if not args.cli:
        return _run_gui()

    out_dir = Path(args.out) if args.out else (_default_output_parent() / sanitize_folder_name(args.name))
    opts = ExportOptions(
        project_name=args.name,
        output_dir=out_dir,
        template=args.template,
        include_pacer=True,
        include_fire=True,
        include_ragdoll=True,
        include_textures=not args.no_textures,
        include_fonts=not args.no_fonts,
        include_net=args.with_net,
        overwrite=args.overwrite,
        run_verify=not args.no_verify,
    )
    res = export_project(opts, repo_root=resolve_payload_root(), progress_cb=print)
    if not res.ok:
        print("EXPORT FAILED:", res.error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if not getattr(sys, "frozen", False):
        raise SystemExit(main())
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException as exc:
        log_path = _write_crash_log()
        headless = any(a in sys.argv[1:] for a in ("--cli", "--check-gui", "-h", "--help"))
        if headless:
            try:
                print(f"FATAL: {type(exc).__name__}: {exc}", file=sys.stderr)
                if log_path is not None:
                    print(f"Crash log: {log_path}", file=sys.stderr)
            except Exception:
                pass
        else:
            _show_fatal_dialog(exc, log_path)
        raise SystemExit(1)

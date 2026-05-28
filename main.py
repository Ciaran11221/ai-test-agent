"""
main.py — AI Test Agent
Entry point and CustomTkinter GUI.
Uses Google Gemini 2.5 Flash Lite — completely free at aistudio.google.com
"""

import os
import sys
import json
import threading
import subprocess

# ── Playwright browser path ───────────────────────────────────────────────────
if getattr(sys, "frozen", False):
    _base = os.path.dirname(sys.executable)
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", os.path.join(_base, "pw-browsers"))

import customtkinter as ctk
from tkinter import filedialog

from browser import BrowserManager
from agent import build_graph

# ── Config helpers ────────────────────────────────────────────────────────────

_CONFIG_PATH = os.path.join(
    os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else ".",
    "config.json",
)

def load_config() -> dict:
    try:
        with open(_CONFIG_PATH) as f:
            return json.load(f)
    except Exception:
        return {}

def save_config(data: dict):
    try:
        with open(_CONFIG_PATH, "w") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass

# ── First-run browser installation ───────────────────────────────────────────

def _browsers_installed() -> bool:
    flag = os.path.join(
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH",
                       os.path.join(os.path.expanduser("~"), ".cache", "ms-playwright")),
        ".installed_by_ai_agent",
    )
    return os.path.exists(flag)

def _mark_browsers_installed():
    browsers_path = os.environ.get(
        "PLAYWRIGHT_BROWSERS_PATH",
        os.path.join(os.path.expanduser("~"), ".cache", "ms-playwright"),
    )
    os.makedirs(browsers_path, exist_ok=True)
    open(os.path.join(browsers_path, ".installed_by_ai_agent"), "w").close()

def run_first_time_setup():
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    win = ctk.CTk()
    win.title("AI Test Agent — First Run Setup")
    win.geometry("480x180")
    win.resizable(False, False)

    ctk.CTkLabel(win, text="Setting up AI Test Agent…",
                 font=("Helvetica", 16, "bold")).pack(pady=(25, 5))
    status_var = ctk.StringVar(value="Downloading Chromium browser (~150 MB). This happens once only.")
    ctk.CTkLabel(win, textvariable=status_var, font=("Helvetica", 12),
                 text_color="gray").pack(pady=5)
    bar = ctk.CTkProgressBar(win, mode="indeterminate")
    bar.pack(padx=40, fill="x", pady=10)
    bar.start()

    def install():
        try:
            from playwright._impl._driver import compute_driver_executable
            driver = str(compute_driver_executable())
            env = {**os.environ, "PLAYWRIGHT_BROWSERS_PATH": os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")}
            subprocess.run([driver, "install", "chromium"], check=True, capture_output=True, env=env)
        except Exception:
            subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"],
                           check=True, capture_output=True)
        _mark_browsers_installed()
        win.after(0, win.destroy)

    threading.Thread(target=install, daemon=True).start()
    win.mainloop()

# ── Main application window ───────────────────────────────────────────────────

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("AI Test Agent  ·  Powered by LangGraph + Playwright + Gemini")
        self.geometry("960x720")
        self.minsize(800, 600)

        self._config  = load_config()
        self._browser = None
        self._running = False
        self._generated_code = ""

        self._build_ui()

    def _build_ui(self):
        # ── Header ────────────────────────────────────────────────────────────
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=25, pady=(20, 5))
        ctk.CTkLabel(header, text="🤖  AI Test Agent",
                     font=("Helvetica", 26, "bold")).pack(side="left")
        ctk.CTkLabel(header, text="LangGraph  ·  Playwright  ·  Gemini 2.5 Flash Lite  [FREE]",
                     font=("Helvetica", 12), text_color="gray60").pack(side="left", padx=15, pady=8)

        # ── Input card ────────────────────────────────────────────────────────
        card = ctk.CTkFrame(self)
        card.pack(fill="x", padx=25, pady=8)
        card.columnconfigure(1, weight=1)

        def row_label(text, r):
            ctk.CTkLabel(card, text=text, anchor="w",
                         font=("Helvetica", 13)).grid(
                             row=r, column=0, padx=(15, 8), pady=8, sticky="w")

        # URL
        row_label("Target URL", 0)
        self._url = ctk.CTkEntry(card, placeholder_text="https://www.saucedemo.com",
                                  font=("Helvetica", 13), height=36)
        self._url.grid(row=0, column=1, padx=(0, 15), pady=8, sticky="ew")
        self._url.insert(0, self._config.get("url", "https://www.saucedemo.com"))

        # Goal
        row_label("Test Goal", 1)
        self._goal = ctk.CTkEntry(
            card,
            placeholder_text="Log in with username standard_user and password secret_sauce",
            font=("Helvetica", 13), height=36,
        )
        self._goal.grid(row=1, column=1, padx=(0, 15), pady=8, sticky="ew")
        self._goal.insert(0, self._config.get(
            "goal", "Log in with username standard_user and password secret_sauce"))

        # API key
        row_label("Gemini API Key", 2)
        self._key = ctk.CTkEntry(
            card,
            placeholder_text="Paste your free Gemini key — aistudio.google.com",
            show="*", font=("Helvetica", 13), height=36,
        )
        self._key.grid(row=2, column=1, padx=(0, 15), pady=8, sticky="ew")

        # Auto-populate key from environment variable if set
        env_key = os.environ.get("GEMINI_API_KEY", "")
        saved_key = self._config.get("api_key", "")
        if env_key:
            self._key.insert(0, env_key)
        elif saved_key:
            self._key.insert(0, saved_key)

        # Options
        opts = ctk.CTkFrame(card, fg_color="transparent")
        opts.grid(row=3, column=0, columnspan=2, padx=12, pady=(2, 10), sticky="w")

        self._show_browser = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(opts, text="Show browser window  (recommended for demos)",
                        variable=self._show_browser,
                        font=("Helvetica", 12)).pack(side="left", padx=5)

        self._remember = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(opts, text="Remember settings",
                        variable=self._remember,
                        font=("Helvetica", 12)).pack(side="left", padx=20)

        # ── Buttons ───────────────────────────────────────────────────────────
        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(pady=8)

        self._run_btn = ctk.CTkButton(btn_row, text="▶   Run Agent",
                                       command=self._run, width=160, height=42,
                                       font=("Helvetica", 14, "bold"))
        self._run_btn.pack(side="left", padx=6)

        self._stop_btn = ctk.CTkButton(btn_row, text="■   Stop",
                                        command=self._stop, width=110, height=42,
                                        font=("Helvetica", 14),
                                        fg_color="#555", hover_color="#444",
                                        state="disabled")
        self._stop_btn.pack(side="left", padx=6)

        self._save_btn = ctk.CTkButton(btn_row, text="💾  Save Test File",
                                        command=self._save_test, width=160, height=42,
                                        font=("Helvetica", 14),
                                        fg_color="#2d6a2d", hover_color="#245224",
                                        state="disabled")
        self._save_btn.pack(side="left", padx=6)

        # ── Output tabs ───────────────────────────────────────────────────────
        self._tabs = ctk.CTkTabview(self, height=300)
        self._tabs.pack(fill="both", expand=True, padx=25, pady=(4, 4))
        self._tabs.add("Agent Log")
        self._tabs.add("Generated Test")

        self._log_box = ctk.CTkTextbox(self._tabs.tab("Agent Log"),
                                        font=("Courier New", 12), state="disabled")
        self._log_box.pack(fill="both", expand=True, padx=4, pady=4)

        self._code_box = ctk.CTkTextbox(self._tabs.tab("Generated Test"),
                                         font=("Courier New", 12), state="disabled")
        self._code_box.pack(fill="both", expand=True, padx=4, pady=4)

        # ── Status bar ────────────────────────────────────────────────────────
        self._status = ctk.StringVar(value="Ready — enter a URL and goal, then click Run Agent.")
        ctk.CTkLabel(self, textvariable=self._status,
                     font=("Helvetica", 11), text_color="gray60",
                     anchor="w").pack(fill="x", padx=28, pady=(0, 12))

    # ── Logging ──────────────────────────────────────────────────────────────

    def _log(self, msg: str):
        self._log_box.configure(state="normal")
        self._log_box.insert("end", msg + "\n")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")

    def _set_status(self, msg: str):
        self._status.set(msg)

    # ── Run / Stop ───────────────────────────────────────────────────────────

    def _run(self):
        url     = self._url.get().strip()
        goal    = self._goal.get().strip()
        api_key = self._key.get().strip()

        if not url or not goal or not api_key:
            self._log("❌  Please fill in URL, Goal, and Gemini API Key before running.")
            return

        if self._remember.get():
            save_config({"url": url, "goal": goal, "api_key": api_key})

        for box in (self._log_box, self._code_box):
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.configure(state="disabled")

        self._generated_code = ""
        self._run_btn.configure(state="disabled")
        self._stop_btn.configure(state="normal")
        self._save_btn.configure(state="disabled")
        self._running = True

        threading.Thread(target=self._agent_thread, args=(url, goal, api_key), daemon=True).start()

    def _stop(self):
        self._running = False
        if self._browser:
            self._browser.stop()
            self._browser = None
        self.after(0, self._log, "\n⛔  Stopped by user.")
        self.after(0, self._set_status, "Stopped.")
        self.after(0, self._agent_done)

    # ── Agent thread ─────────────────────────────────────────────────────────

    def _agent_thread(self, url: str, goal: str, api_key: str):
        try:
            self._tlog("🌐  Starting browser...")
            self._tstatus("Launching browser…")

            self._browser = BrowserManager()
            self._browser.start(headless=not self._show_browser.get())

            self._tlog("⚙️   Building LangGraph agent…\n")
            self._tstatus("Building agent graph…")

            from langchain_google_genai import ChatGoogleGenerativeAI
            from langchain_core.rate_limiters import InMemoryRateLimiter

            rate_limiter = InMemoryRateLimiter(
                requests_per_second=0.2,
                check_every_n_seconds=0.5,
                max_bucket_size=2,
            )

            llm = ChatGoogleGenerativeAI(
                model="gemini-2.5-flash-lite",
                google_api_key=api_key,
                temperature=0,
                rate_limiter=rate_limiter,
            )

            graph = build_graph(llm, self._browser, log_cb=self._tlog)
            self._tstatus("Agent running…")

            result = graph.invoke({
                "url":             url,
                "goal":            goal,
                "plan":            [],
                "step_index":      0,
                "observations":    [],
                "actions_taken":   [],
                "generated_tests": "",
                "error":           None,
            })

            if result.get("generated_tests"):
                self.after(0, self._show_code, result["generated_tests"])

            self._tlog("\n🎉  Done! Switch to the 'Generated Test' tab to see your pytest file.")
            self._tstatus("✅  Agent completed successfully.")

        except Exception as exc:
            self._tlog(f"\n❌  Error: {exc}")
            self._tstatus(f"Error — {str(exc)[:60]}")
        finally:
            if self._browser:
                self._browser.stop()
                self._browser = None
            self.after(0, self._agent_done)

    def _tlog(self, msg: str):
        self.after(0, self._log, msg)

    def _tstatus(self, msg: str):
        self.after(0, self._set_status, msg)

    def _agent_done(self):
        self._run_btn.configure(state="normal")
        self._stop_btn.configure(state="disabled")
        self._running = False

    # ── Code output ──────────────────────────────────────────────────────────

    def _show_code(self, code: str):
        self._generated_code = code
        self._code_box.configure(state="normal")
        self._code_box.insert("1.0", code)
        self._code_box.configure(state="disabled")
        self._tabs.set("Generated Test")
        self._save_btn.configure(state="normal")

    def _save_test(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".py",
            filetypes=[("Python files", "*.py"), ("All files", "*.*")],
            initialfile="test_generated.py",
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self._generated_code)
            self._log(f"\n💾  Test file saved to: {path}")


# ── Entry point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    if not _browsers_installed():
        run_first_time_setup()

    app = App()
    app.mainloop()
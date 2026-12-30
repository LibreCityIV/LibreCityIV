"""Small desktop frontend. Only the Tk thread touches widgets."""
import locale
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, font, ttk


def russian():
    if sys.platform == "win32":
        import ctypes
        return ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff == 0x19
    language = locale.getlocale()[0]
    if sys.platform == "darwin" and language in (None, "C", "POSIX"):
        try:
            preferences = subprocess.check_output(
                ["/usr/bin/defaults", "read", "-g", "AppleLanguages"],
                stderr=subprocess.DEVNULL, timeout=2, text=True)
            language = preferences.strip("( \n\t\"").split(",")[0]
        except (OSError, subprocess.SubprocessError):
            pass
    return (language or "").lower().startswith("ru")


def run(build, output: Path):
    ru = russian()

    def tr(en, ru_text):
        return ru_text if ru else en

    stages = {
        "check": tr("Checking game files", "Проверка файлов игры"),
        "analyze": tr("Analyzing GTAIV.exe", "Анализ GTAIV.exe"),
        "prepare": tr("Preparing code", "Подготовка кода"),
        "compile": tr("Compiling for ARM64", "Компиляция для ARM64"),
        "link": tr("Linking libraries", "Компоновка библиотек"),
        "sign": tr("Signing APK", "Подпись APK"),
        "verify": tr("Verifying APK", "Проверка APK"),
        "ready": tr("APK ready", "APK готов"),
    }
    choose = tr("Choose game folder", "Выбрать папку с игрой")
    reveal = tr("Show APK in folder", "Показать APK в папке")
    subtitle = "Complete Edition 1.2.0.59   ·   Android ARM64"
    bg, text, dim, accent = "#101925", "#fff8e9", "#b7c8db", "#ffb365"

    root = tk.Tk()
    root.title("LibreCity IV Builder")
    root.resizable(False, False)
    root.configure(background=bg)
    ui = font.nametofont("TkDefaultFont")
    family = ui.actual("family")
    unit = ui.metrics("linespace")
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TButton", font=(family, 11, "bold"), anchor="center",
                    foreground=bg, background=accent, borderwidth=0, focuscolor=bg,
                    padding=(unit, unit * 3 // 4))
    style.map("TButton", background=[("disabled", "#748396"), ("pressed", "#ed9e4f"),
                                     ("active", "#ffca8d")])
    style.configure("Quiet.TButton", font=(family, 10), foreground=dim, background=bg,
                    focuscolor=dim, padding=(unit, unit // 2))
    style.map("Quiet.TButton", background=[("active", "#203044")])
    style.configure("Horizontal.TProgressbar", background=accent, troughcolor="#344153",
                    borderwidth=0, thickness=max(4, unit // 3))

    body = tk.Frame(root, bg=bg, padx=unit * 2, pady=unit * 2)
    body.pack()
    tk.Label(body, text="LibreCity IV", bg=bg, fg=text, font=(family, 23, "bold")).pack()
    status = tk.Label(body, bg=bg, fg=dim, font=(family, 10), wraplength=unit * 22)
    status.pack(pady=(unit // 2, 0))
    line = tk.Frame(body, bg=bg, width=unit * 22, height=2 * unit)
    line.pack()
    progress = ttk.Progressbar(line)
    primary = ttk.Button(body)
    primary.pack(fill="x")
    secondary = ttk.Button(body, style="Quiet.TButton")

    events = SimpleQueue()
    cancel = threading.Event()
    running = closing = False
    folder = None
    apk = output

    def show_apk():
        if not apk.is_file():
            idle()
            return
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["/usr/bin/open", "-R", apk])
            elif sys.platform == "win32":
                os.startfile(apk.parent)
            else:
                subprocess.Popen(["xdg-open", apk.parent])
        except OSError:
            status.configure(text=str(apk))

    def pick():
        if running:
            return
        selected = filedialog.askdirectory(parent=root, title=choose, mustexist=True)
        if selected:
            start(Path(selected))

    def idle(message=subtitle, *, error=False, ready=False):
        nonlocal running
        running = False
        progress.stop()
        progress.place_forget()
        status.configure(text=message, fg="#ffad98" if error else dim)
        secondary.pack_forget()
        primary.state(["!disabled"])
        if error or ready:
            primary.configure(text=reveal if ready else tr("Retry", "Повторить"),
                              command=show_apk if ready else lambda: start(folder))
            secondary.configure(text=choose, command=pick)
        else:
            primary.configure(text=choose, command=pick)
            if not apk.is_file():
                return
            secondary.configure(text=reveal, command=show_apk)
        secondary.pack(fill="x", pady=(unit // 2, 0))

    def stop():
        cancel.set()
        primary.state(["disabled"])
        status.configure(text=tr("Stopping…", "Остановка…"))

    def report(key, done=0, total=0):
        events.put(("progress", (key, done, total)))

    def explain(error):
        message = str(error).strip()
        if not message:
            return tr("Build failed", "Ошибка сборки")
        if not ru:
            return message
        errors = {
            "Select the folder": "Выберите папку с GTAIV.exe.",
            "Unsupported GTAIV.exe": "Нужен оригинальный GTAIV.exe версии 1.2.0.59.",
            "Another build": "Сборка уже запущена.",
            "Free 3 GB": "Освободите 3 ГБ для сборки.",
            "Use a newer": "Установите последнюю версию Builder.",
            "Restore the original": "Для обновления восстановите исходный каталог identity.",
            "Corrupt kit": "Файлы Builder повреждены. Распакуйте приложение заново.",
            "Wrong Builder": "Распакуйте полный комплект Builder.",
        }
        if message.startswith("Missing or changed CE groups:"):
            return "Проверьте исходные файлы в " + message.split(": ", 1)[1]
        if " failed. See " in message:
            return "Сбой сборки. Журнал в " + message.split(" failed. See ", 1)[1]
        return next((text for key, text in errors.items() if message.startswith(key)), message)

    def worker(selected):
        try:
            path = build(selected, report, cancel)
        except (Exception, SystemExit) as exc:
            events.put(("error", explain(exc)))
        else:
            events.put(("done", path))

    def poll():
        nonlocal apk
        latest = None
        try:
            while True:
                kind, data = events.get_nowait()
                if kind == "progress":
                    latest = data
                    continue
                if closing:
                    root.destroy()
                elif kind == "done":
                    apk = data
                    idle(stages["ready"], ready=True)
                elif cancel.is_set():
                    idle()
                else:
                    idle(data[:300], error=True)
                return
        except Empty:
            pass
        if latest and not cancel.is_set():
            key, done, total = latest
            label = stages.get(key, stages["prepare"])
            if total > 0:
                progress.stop()
                progress.configure(mode="determinate", maximum=total, value=done)
                label += f"   {done * 100 // total}%"
            elif str(progress["mode"]) != "indeterminate":
                progress.configure(mode="indeterminate", maximum=100, value=0)
                progress.start(15)
            status.configure(text=label)
        root.after(80, poll)

    def start(selected):
        nonlocal running, folder
        if running:
            return
        running, folder = True, selected
        cancel.clear()
        secondary.pack_forget()
        primary.configure(text=tr("Cancel", "Остановить"), command=stop)
        primary.focus_set()
        status.configure(text=stages["check"], fg=dim)
        progress.configure(mode="indeterminate", maximum=100, value=0)
        progress.place(relx=0, rely=.5, relwidth=1, anchor="w")
        progress.start(15)
        threading.Thread(target=worker, args=(selected,)).start()
        root.after(80, poll)

    def close():
        nonlocal closing
        if running:
            closing = True
            stop()
        else:
            root.destroy()

    def enter(event):
        button = secondary if event.widget is secondary and not running else primary
        button.invoke()
        return "break"

    root.protocol("WM_DELETE_WINDOW", close)
    root.bind("<Escape>", lambda event: stop() if running else close())
    for widget in (root, primary, secondary):
        widget.bind("<Return>", enter)
    idle()
    root.mainloop()

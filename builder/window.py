"""Small desktop frontend. Only the Tk thread touches widgets."""
import locale
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import stat
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, font, ttk
import webbrowser

from acquire import download_folder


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


bg, text, dim, accent = "#101925", "#fff8e9", "#b7c8db", "#ffb365"


def _modal(root, dialog, initial, unit):
    dialog.update_idletasks()
    x = root.winfo_rootx() + (root.winfo_width() - dialog.winfo_reqwidth()) // 2
    y = root.winfo_rooty() + (root.winfo_height() - dialog.winfo_reqheight()) // 2
    x = max(0, min(x, root.winfo_screenwidth() - dialog.winfo_reqwidth()))
    y = max(0, min(y, root.winfo_screenheight() - dialog.winfo_reqheight() - unit * 4))
    dialog.geometry(f"+{x}+{y}")
    if root.winfo_viewable():
        dialog.deiconify()
    dialog.grab_set()
    initial.focus_set()
    root.wait_window(dialog)


def _scroll(dialog, unit, height):
    panel = tk.Frame(dialog, bg=bg)
    panel.pack(fill="both", expand=True)
    view = tk.Canvas(panel, width=unit * 32, height=height,
                     highlightthickness=0, bg=bg, yscrollincrement=1)
    scrollbar = ttk.Scrollbar(panel, orient="vertical", command=view.yview)
    scrollbar.pack(side="right", fill="y")
    view.configure(yscrollcommand=scrollbar.set)
    view.pack(side="left", fill="both", expand=True)
    listing = tk.Frame(view, bg=bg)
    inner = view.create_window(0, 0, anchor="nw", window=listing)
    view.bind("<Configure>", lambda e: view.itemconfigure(inner, width=e.width))
    listing.bind("<Configure>", lambda e: view.configure(scrollregion=view.bbox("all")))

    def wheel(event):
        raw = sys.platform == "darwin" and tk.TkVersion < 9
        delta = event.delta if raw else event.delta / 120
        view.yview_scroll(-int(delta * unit * 2), "units")
        return "break"

    def touchpad(event):
        _, dy = dialog.tk.call("tk::PreciseScrollDeltas", event.delta)
        view.yview_scroll(-dy, "units")
        return "break"

    dialog.bind("<MouseWheel>", wheel)
    if dialog.tk.call("tk", "windowingsystem") == "x11":
        dialog.bind("<Button-4>", lambda _: view.yview_scroll(-2 * unit, "units"))
        dialog.bind("<Button-5>", lambda _: view.yview_scroll(2 * unit, "units"))
    if tk.TkVersion >= 9:
        dialog.bind("<TouchpadScroll>", touchpad)
    return view, listing


def _invoke(event):
    event.widget.invoke()
    return "break"


def _reveal(view, row, first=False):
    top = (row.winfo_y() if not first else 0) - view.canvasy(0)
    bottom = top + row.winfo_height() - view.winfo_height()
    if top < 0 or bottom > 0:
        view.yview_scroll(int(top if top < 0 else bottom), "units")


_ARCHIVES = (".zip", ".7z", ".rar", ".001", ".002", ".003", ".img")


def _archives():
    """Track only newly completed archives while the picker is open."""
    found = {}
    try:
        for path in download_folder().iterdir():
            if path.suffix.casefold() in _ARCHIVES:
                try:
                    info = path.lstat()
                except OSError:
                    continue
                if stat.S_ISREG(info.st_mode) and info.st_size:
                    found[path.name] = (info.st_size, info.st_mtime_ns)
    except OSError:
        pass
    return found


def _ask_files(root, requests, tr, cancel, rescan):
    dialog = tk.Toplevel(root, background=bg)
    dialog.withdraw()
    dialog.transient(root)
    dialog.resizable(False, False)
    title = tr("Mod downloads", "Загрузка модов")
    dialog.title(title)
    ui = font.nametofont("TkDefaultFont")
    family = ui.actual("family")
    unit = ui.metrics("linespace")
    pending = object()
    selected = pending
    choosing = False

    def finish(paths):
        nonlocal selected
        selected = paths
        dialog.destroy()

    def choose(folder=False):
        nonlocal choosing
        choosing = True
        try:
            if folder:
                path = filedialog.askdirectory(parent=dialog, mustexist=True, title=tr("Choose folder", "Выбрать папку"))
                paths = [path] if path else []
            else:
                types = [(tr("Archives", "Архивы"), tuple("*" + ext for ext in _ARCHIVES)),
                         (tr("All files", "Все файлы"), "*")]
                paths = filedialog.askopenfilenames(parent=dialog, title=title, filetypes=types)
            if paths:
                finish([Path(path) for path in paths])
        finally:
            choosing = False

    def open_site(url):
        try:
            if webbrowser.open(url):
                return
        except (OSError, webbrowser.Error):
            pass
        note.configure(fg="#ffad98", text=tr("Could not open the browser.", "Не удалось открыть браузер."))

    header = tk.Frame(dialog, bg=bg)
    header.pack(fill="x", padx=unit, pady=(unit, 0))
    tk.Label(header, text=title, bg=bg, fg=text, font=(family, 14, "bold")).pack(side="left")
    for label, command in ((tr("Folder…", "Папка…"), lambda: choose(True)),
                           (tr("Files…", "Файлы…"), choose)):
        ttk.Button(header, text=label, style="Quiet.TButton", width=-1, command=command).pack(side="right")
    note = tk.Label(dialog, bg=bg, fg=dim, font=(family, 10), wraplength=unit * 30, justify="left",
                    text=tr("Save archives to Downloads for automatic detection, or choose files above.",
                            "Сохраните архивы в «Загрузки». Builder найдёт их автоматически."))
    if requests[0].get("retry"):
        note.configure(text=tr("No matching files yet. Check the version or select the unpacked folder.",
                               "Подходящих файлов пока нет. Проверьте версию или выберите распакованную папку."))
    note.pack(anchor="w", padx=unit, pady=(unit // 3, unit))
    view, listing = _scroll(dialog, unit, min(unit * 23, root.winfo_screenheight() // 3))
    links = []
    for item in requests:
        row = tk.Frame(listing, bg=bg, pady=unit // 2)
        row.pack(fill="x", padx=unit)
        url = item["url"]
        if url and url.startswith(("https://", "http://")):
            link = ttk.Button(row, text=tr("Open site ↗", "На сайт ↗"), style="Link.TButton",
                              command=lambda url=url: open_site(url), width=-1)
            link.pack(side="right", padx=(unit // 2, 0))
            link.bind("<FocusIn>", lambda e, row=row: _reveal(view, row))
            links.append(link)
        for label, color, weight in ((item["name"], text, "bold"),
                                     (tr(item["hint_en"], item["hint_ru"]), dim, "normal")):
            if label:
                tk.Label(row, text=label, bg=bg, fg=color, justify="left", wraplength=unit * 23,
                         font=(family, 10, weight)).pack(anchor="w")
    footer = tk.Frame(dialog, bg=bg)
    footer.pack(fill="x", padx=unit, pady=unit)
    ttk.Button(footer, text=tr("Cancel", "Отмена"), style="Quiet.TButton", width=-1,
               command=dialog.destroy).pack(side="left")
    ttk.Button(footer, text=tr("Continue without these", "Без этих модов"), style="Quiet.TButton",
               width=-1, command=lambda: finish(None)).pack(side="left")
    check = ttk.Button(footer, text=tr("Check again", "Проверить"), command=lambda: finish([]), width=-1)
    check.pack(side="right")
    for button in header.winfo_children()[1:] + links + footer.winfo_children():
        button.bind("<Return>", _invoke)
    dialog.bind("<Escape>", lambda e: dialog.destroy())
    dialog.update_idletasks()
    view.configure(height=min(view.winfo_reqheight(), listing.winfo_reqheight()))

    def watch():
        nonlocal timer
        if not choosing and (cancel.is_set() or rescan.is_set()):
            finish([])
        else:
            timer = root.after(200, watch)

    timer = root.after(200, watch)
    try:
        _modal(root, dialog, check, unit)
    finally:
        root.after_cancel(timer)
    if selected is pending:
        cancel.set()
        return None
    return selected


def _pick_mods(root, mods, selected, tr):
    dialog = tk.Toplevel(root, background=bg)
    dialog.withdraw()
    dialog.title(tr("Mods", "Моды"))
    dialog.transient(root)
    dialog.resizable(False, False)
    ui = font.nametofont("TkDefaultFont")
    family = ui.actual("family")
    unit = ui.metrics("linespace")
    rows = []
    values = [tk.BooleanVar(dialog, mod["id"] in selected) for mod in mods]
    count = tk.Label(dialog, bg=bg, fg=text, font=(family, 14, "bold"))
    count.pack(anchor="w", padx=unit, pady=unit)

    def update():
        n = sum(value.get() for value in values)
        size = sum(m["size"] for m, v in zip(mods, values) if v.get()) / 10**9
        count.configure(text=tr(f"Mods  ·  {n} of {len(mods)}  ·  {size:.2f} GB",
                                f"Моды  ·  {n} из {len(mods)}  ·  {size:.2f} ГБ"))

    def reset(defaults):
        for mod, value in zip(mods, values):
            value.set(defaults and mod["default"])
        update()

    def apply():
        nonlocal selected
        selected = tuple(mod["id"] for mod, value in zip(mods, values) if value.get())
        dialog.destroy()

    view, listing = _scroll(dialog, unit, min(unit * 29, root.winfo_screenheight() // 2))

    def focus(index, *, move=True):
        row, box = rows[index]
        if move:
            box.focus_set()
        _reveal(view, row, first=not index)
        return "break"

    def click(index):
        focus(index)
        rows[index][1].invoke()
        return "break"

    for i, (mod, value) in enumerate(zip(mods, values)):
        if not i or mod["default"] != mods[i - 1]["default"]:
            heading = (tr("On by default", "Включены по умолчанию") if mod["default"]
                       else tr("Optional", "Дополнительно"))
            tk.Label(listing, text=heading, bg=bg, fg=accent, font=(family, 10, "bold")).pack(
                anchor="w", padx=unit, pady=(unit // 2, 0))
        row = tk.Frame(listing, bg=bg, pady=unit // 2)
        row.pack(fill="x", padx=unit)
        box = ttk.Checkbutton(row, variable=value, command=update, takefocus=True)
        box.grid(row=0, column=0, sticky="nw", padx=(0, unit // 3))
        rows.append((row, box))
        name = mod["name"] + ("  ·  " + mod["browser"] if mod.get("browser") else "")
        for line, label in enumerate((name, tr(mod["en"], mod["ru"]))):
            item = tk.Label(row, text=label, justify="left", bg=bg, fg=dim if line else text,
                            font=(family, 10, "normal" if line else "bold"), wraplength=unit * 27)
            item.grid(row=line, column=1, sticky="w")
            item.bind("<Button-1>", lambda e, index=i: click(index))
        box.bind("<FocusIn>", lambda e, index=i: focus(index, move=False))
        box.bind("<Up>", lambda e, index=i: focus(max(0, index - 1)))
        box.bind("<Down>", lambda e, index=i: focus(min(len(rows) - 1, index + 1)))
        box.bind("<Return>", lambda e, index=i: click(index))

    dialog.bind("<Home>", lambda e: focus(0))
    dialog.bind("<End>", lambda e: focus(len(rows) - 1))
    dialog.bind("<Escape>", lambda e: dialog.destroy())
    footer = tk.Frame(dialog, bg=bg)
    footer.pack(fill="x", padx=unit, pady=unit)
    for label, action in ((tr("Defaults", "По умолчанию"), lambda: reset(True)),
                          (tr("Clear all", "Снять все"), lambda: reset(False)),
                          (tr("Done", "Готово"), apply)):
        button = ttk.Button(footer, text=label, command=action, width=-1,
                            style="TButton" if action is apply else "Quiet.TButton")
        button.pack(side="right" if action is apply else "left")
        button.bind("<Return>", _invoke)
    update()
    _modal(root, dialog, rows[0][1], unit)
    return selected


def run(build, output: Path, mods, acquire=None):
    ru = russian()

    def tr(en, ru_text):
        return ru_text if ru else en

    stages = {
        "check": tr("Checking game files", "Проверка файлов игры"),
        "download": tr("Downloading mods", "Загрузка модов"),
        "import": tr("Importing mods", "Импорт модов"),
        "analyze": tr("Analyzing GTAIV.exe", "Анализ GTAIV.exe"),
        "prepare": tr("Preparing code", "Подготовка кода"),
        "compile": tr("Compiling for ARM64", "Компиляция для ARM64"),
        "link": tr("Linking libraries", "Компоновка библиотек"),
        "mods": tr("Installing mods", "Установка модов"),
        "sign": tr("Signing APK", "Подпись APK"),
        "verify": tr("Verifying APK", "Проверка APK"),
        "ready": tr("APK ready", "APK готов"),
    }
    choose = tr("Choose game folder", "Выбрать папку с игрой")
    reveal = tr("Show APK in folder", "Показать APK в папке")
    subtitle = "Complete Edition 1.2.0.59   ·   Android ARM64"
    defaults = tuple(mod["id"] for mod in mods if mod["default"])
    selection = defaults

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
    style.configure("Link.TButton", font=(family, 10, "bold"), foreground=accent, background=bg,
                    focuscolor=accent, padding=(unit // 3, unit // 2))
    style.map("Link.TButton", background=[("active", "#203044")])
    style.configure("TCheckbutton", background=bg, focuscolor=accent, indicatorbackground=bg,
                    indicatorforeground=bg)
    style.map("TCheckbutton", background=[("active", bg)],
              indicatorbackground=[("selected", accent), ("active", dim)])
    style.configure("Vertical.TScrollbar", background="#40516a", troughcolor=bg, bordercolor=bg,
                    lightcolor=bg, darkcolor=bg, arrowcolor=dim)
    style.map("Vertical.TScrollbar", background=[("active", "#617591")])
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
    selector = ttk.Button(body, style="Quiet.TButton")

    events = SimpleQueue()
    cancel = threading.Event()
    running = closing = False
    folder = None
    apk = output
    backup = None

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

    def choose_mods():
        nonlocal selection
        if not running:
            before = selection
            selection = _pick_mods(root, mods, selection, tr)
            update_mods()
            if before != selection and folder is not None:
                idle()
                primary.configure(text=tr("Build APK", "Собрать APK"), command=lambda: start(folder))
                secondary.configure(text=choose, command=pick)
                secondary.pack(fill="x", pady=(unit // 2, 0))

    def update_mods():
        n = len(selection)
        label = tr(f"Mods  ·  {n} of {len(mods)}", f"Моды  ·  {n} из {len(mods)}")
        if selection == defaults:
            label += tr("  ·  Defaults", "  ·  По умолчанию")
        selector.configure(text=label)

    def idle(message=subtitle, *, error=False, ready=False):
        nonlocal running
        running = False
        progress.stop()
        progress.place_forget()
        status.configure(text=message, fg="#ffad98" if error else dim)
        secondary.pack_forget()
        if mods:
            update_mods()
            selector.pack(fill="x", pady=(unit // 2, 0))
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
            "No compatible GTAIV.exe": "Не найден совместимый GTAIV.exe. Выберите папку с PC Complete Edition 1.2.0.59.",
            "Another build": "Сборка уже запущена.",
            "Missing or incomplete mod": "Файлы мода не найдены. Распакуйте Builder заново.",
            "Damaged mod": "Повреждён файл мода. Распакуйте Builder заново.",
            "Use a newer": "Установите последнюю версию Builder.",
            "Restore the original": "Для обновления восстановите исходный каталог identity.",
            "Corrupt kit": "Файлы Builder повреждены. Распакуйте приложение заново.",
            "Wrong Builder": "Распакуйте полный комплект Builder.",
        }
        if message.startswith("Unsupported GTAIV.exe"):
            return (message.replace("Unsupported GTAIV.exe", "Неподдерживаемый GTAIV.exe", 1)
                    .replace("Select PC Complete Edition", "Выберите папку с PC Complete Edition")
                    .replace("Use PC Complete Edition", "Нужна PC Complete Edition"))
        if message.startswith("Free ") and message.endswith(" GB for the build."):
            return f"Освободите {message.split()[1]} ГБ для сборки."
        if " failed. See " in message:
            return "Сбой сборки. Журнал в " + message.split(" failed. See ", 1)[1]
        return next((text for key, text in errors.items() if message.startswith(key)), message)

    def ask(requests):
        if not requests:
            return []
        answer = SimpleQueue()
        rescan = threading.Event()
        previous = initial = _archives()
        events.put(("files", (requests, answer, rescan)))
        while not cancel.is_set():
            try:
                reply = answer.get(timeout=1)
            except Empty:
                current = _archives()
                if any(initial.get(name) != state == previous.get(name) for name, state in current.items()):
                    rescan.set()
                previous = current
                continue
            if isinstance(reply, Exception):
                raise reply
            if not cancel.is_set():
                return reply
            break
        raise InterruptedError("Cancelled.")

    def worker(selected, mod_ids):
        try:
            if acquire is not None:
                mod_ids = tuple(acquire(selected, report, cancel, mod_ids, ask))
                if cancel.is_set():
                    raise InterruptedError("Cancelled.")
            path = build(selected, report, cancel, mod_ids)
        except (Exception, SystemExit) as exc:
            events.put(("error", explain(exc)))
        else:
            events.put(("done", (path, mod_ids)))

    def poll():
        nonlocal apk, backup, selection
        latest = None
        try:
            while True:
                kind, data = events.get_nowait()
                if kind == "progress":
                    if data[0] == "backup":
                        backup = data[1]
                        continue
                    latest = data
                    continue
                if kind == "files":
                    requests, answer, rescan = data
                    if not cancel.is_set():
                        progress.stop()
                        progress.configure(mode="determinate", value=0)
                        status.configure(text=tr("Waiting for mod files", "Ожидание файлов модов"))
                        try:
                            answer.put(_ask_files(root, requests, tr, cancel, rescan))
                        except Exception as exc:
                            answer.put(exc)
                        latest = ("import", 0, 0)
                    continue
                if closing:
                    root.destroy()
                elif kind == "done":
                    apk, selection = data
                    hint = tr(f"Copy {backup} to the device as GTAIV.exe.",
                              f"На устройство скопируйте {backup} под именем GTAIV.exe.")
                    idle(stages["ready"] + ("\n" + hint if backup else ""), ready=True)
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
        nonlocal running, folder, backup
        backup = None
        if running:
            return
        running, folder = True, selected
        cancel.clear()
        secondary.pack_forget()
        selector.pack_forget()
        primary.configure(text=tr("Cancel", "Остановить"), command=stop)
        primary.focus_set()
        status.configure(text=stages["check"], fg=dim)
        progress.configure(mode="indeterminate", maximum=100, value=0)
        progress.place(relx=0, rely=.5, relwidth=1, anchor="w")
        progress.start(15)
        threading.Thread(target=worker, args=(selected, selection)).start()
        root.after(80, poll)

    def close():
        nonlocal closing
        if running:
            closing = True
            stop()
        else:
            root.destroy()

    def enter(event):
        button = event.widget if event.widget in (secondary, selector) and not running else primary
        button.invoke()
        return "break"

    selector.configure(command=choose_mods)
    root.protocol("WM_DELETE_WINDOW", close)
    root.bind("<Escape>", lambda event: stop() if running else close())
    for widget in (root, primary, secondary, selector):
        widget.bind("<Return>", enter)
    idle()
    root.mainloop()

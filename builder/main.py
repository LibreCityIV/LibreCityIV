"""Double-click or run with the game directory as the sole positional argument."""
from pathlib import Path
import os
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine
import mods
import acquire
import sources


def main():
    os.umask(0o077)
    home = engine.data_home()

    catalog = mods.catalog(engine.RUNTIME)
    for mod in catalog:
        if mod["id"] in sources.BROWSER:
            mod["browser"] = "Nexus Mods"
        elif mod["id"] == "trees":
            mod["browser"] = "Discord"

    def build(folder, report, cancel, selected):
        return engine.Build(engine.RUNTIME, home, report, cancel, selected).execute(folder)

    if len(sys.argv) == 1:
        if sys.platform == "linux" and not os.environ.get("DISPLAY"):
            sys.exit("Open Builder on an X11 or XWayland desktop, or run with --help for CLI options.")
        import window

        def prepare(folder, report, cancel, selected, ask):
            return acquire.prepare(engine.RUNTIME, home, folder, report, cancel, selected, ask)

        window.run(build, home / engine.NAME, catalog, acquire=prepare)
        return
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path, nargs="?")
    parser.add_argument("--list-mods", action="store_true")
    choices = parser.add_mutually_exclusive_group()
    choices.add_argument("--no-mods", action="store_true")
    choices.add_argument("--mods", help="Comma-separated mod IDs or all")
    parser.add_argument("--import-mods", type=Path, action="append", default=[], metavar="PATH",
                        help="Select a mod archive or directory. Repeat for more files.")
    parser.add_argument("--offline", action="store_true", help="Only use files already on this computer")
    parser.add_argument("--home", type=Path, help="Private output and signing directory")
    args = parser.parse_args()
    if args.list_mods:
        for mod in catalog:
            enabled = "*" if mod["default"] else " "
            print(f"{enabled} {mod['id']}  {mod['name']}  {mod['en']}")
        return
    if not args.game:
        parser.error("Choose the game folder")
    selected = tuple(m["id"] for m in catalog if m["default"])
    if args.no_mods:
        selected = ()
    elif args.mods is not None:
        available = {m["id"] for m in catalog}
        selected = mods.IDS if args.mods == "all" else tuple(key.strip() for key in args.mods.split(","))
        if not available or set(selected) - available:
            parser.error("Unknown or unavailable mod. See --list-mods.")
    if args.home:
        home = args.home.resolve()
    last = None

    def report(key, done=0, total=0):
        nonlocal last
        if key == "backup":
            print(f"Copy {done} as GTAIV.exe in the device game folder.", flush=True)
            return
        value = f"{key} {done * 10 // total * 10}%" if total > 5 else key
        if value != last:
            print(value, flush=True)
            last = value

    cancel = threading.Event()
    import signal
    signal.signal(signal.SIGINT, lambda *_: cancel.set())
    try:
        selected = acquire.prepare(engine.RUNTIME, home, args.game, report, cancel, selected,
                                   extras=args.import_mods, offline=args.offline)
        print(build(args.game, report, cancel, selected))
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()

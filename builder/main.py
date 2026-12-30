"""Double-click or run with the game directory as the sole positional argument."""
from pathlib import Path
import os
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine


def main():
    os.umask(0o077)
    home = engine.data_home()

    def build(folder, report, cancel):
        return engine.Build(engine.RUNTIME, home, report, cancel).execute(folder)

    if len(sys.argv) == 1:
        import window
        window.run(build, home / engine.NAME)
        return
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--home", type=Path, help="Private output and signing directory")
    args = parser.parse_args()
    if args.home:
        home = args.home.resolve()
    last = None

    def report(key, done=0, total=0):
        nonlocal last
        value = f"{key} {done * 10 // total * 10}%" if total > 5 else key
        if value != last:
            print(value, flush=True)
            last = value

    cancel = threading.Event()
    import signal
    signal.signal(signal.SIGINT, lambda *_: cancel.set())
    try:
        print(build(args.game, report, cancel))
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()

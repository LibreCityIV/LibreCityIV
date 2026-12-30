"""Run one cancellable stage under the bundled isolated interpreter."""
from pathlib import Path
import runpy
import sys


def main():
    _, kit, stage, *args = sys.argv
    scripts = Path(kit) / "source/fold8/checks"
    sys.path.insert(0, str(scripts))
    if stage not in ("ce_cfg", "lift"):
        raise ValueError("Unknown stage")
    script = scripts / (stage + ".py")
    sys.argv = [str(script), *args]
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()

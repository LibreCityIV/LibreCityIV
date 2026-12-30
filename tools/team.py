"""Local Git worktrees for one round of parallel work. No commits, merges or device access."""
import argparse
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
BASE_ROLES = ("core", "runtime", "graphics", "performance")
# team.json stores only a count. Keep the existing worktree names for each size.
ROUND_ROLES = {
    3: BASE_ROLES[:3],
    4: BASE_ROLES,
    5: (*BASE_ROLES, "benchmarks"),
    6: (*BASE_ROLES, "rage", "scenarios"),
}
# Only the shared entry points. Other files are divided by the current task.
OWNERS = {
    "core": {"AGENTS.md", "RECOMP-PLAN.md", "fold8/STATUS.md", "CMakeLists.txt",
             "cmake/Runtime.cmake", "android/app/src/main/cpp/jni_bridge.cpp",
             "android/app/src/main/cpp/CMakeLists.txt",
             "android/app/src/main/java/com/gta4recomp/MainActivity.kt"},
    "runtime": {"runtime/win32/kernel32_shim.c"},
    "graphics": {"tools/android/apply_dxvk_android_patch.py",
                 "runtime/d3d9_bridge/dxvk_backend.cpp"},
    "performance": {"tools/android/fold8_clock.h"},
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def git(path, *args):
    cmd = ["git", "--no-optional-locks", "-C", str(path), *args]
    p = subprocess.run(cmd, capture_output=True)
    require(p.returncode == 0, os.fsdecode(p.stderr).strip() or f"git {args[0]} failed")
    return os.fsdecode(p.stdout).rstrip("\n")


def common(path):
    return (path / git(path, "rev-parse", "--git-common-dir")).resolve()


def branch(folder, role):
    return f"team/{folder.name}/{role}"


def changes(path, base, head):
    # Include both sides of renames and all index, working tree and untracked paths.
    names = set()
    for args in (("diff", "--name-only", "--no-renames", base, head),
                 ("diff", "--name-only", "--no-renames", "--cached"),
                 ("diff", "--name-only", "--no-renames"),
                 ("ls-files", "--others", "--exclude-standard")):
        names.update(git(path, *args, "-z").split("\0"))
    return names - {""}


def busy(path):
    gitdir = Path(git(path, "rev-parse", "--absolute-git-dir"))
    operations = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply",
                  "rebase-merge", "sequencer", "BISECT_START")
    return any((gitdir / flag).exists() for flag in operations) or bool(
        git(path, "status", "--porcelain=v1", "--untracked-files=all", "--ignore-submodules=none"))


def start(folder, count, apply):
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", folder.name),
            "Use a short lowercase round name such as m0a")
    require(not folder.exists() and folder.parent.is_dir(), "Choose a new folder under an existing parent")
    require(not any((p / ".git").exists() or p.name == ".git" for p in folder.parents)
            and not folder.is_relative_to(common(ROOT)), "Choose a folder outside all checkouts")
    roles = ROUND_ROLES[count]
    base = git(ROOT, "rev-parse", "HEAD")
    prefix = f"refs/heads/team/{folder.name}"
    require(not git(ROOT, "for-each-ref", "--format=%(refname)", prefix),
            "Round branches already exist. Check status or use a new name")
    print("Base", base)
    for role in roles:
        print(branch(folder, role), folder / role)
    if busy(ROOT):
        message = ("Source has local changes or a Git operation in progress. "
                   "Review and commit the intended baseline first. No worktrees created")
        require(not apply, message)
        print("Preview blocked for creation.", message)
        return
    if not apply:
        print("Preview only. Add --apply to create these local worktrees")
        return
    require(git(ROOT, "rev-parse", "HEAD") == base, "Source revision changed during startup")
    folder.mkdir(mode=0o700)
    (folder / "team.json").write_text(json.dumps({"base": base, "agents": count}) + "\n")
    for role in roles:
        git(ROOT, "worktree", "add", "-b", branch(folder, role), str(folder / role), base)
        require(check_member(folder, role, base) == base, f"Unexpected HEAD after creating {role}")
        print("Created", role)


def load(folder):
    require((folder / "team.json").is_file(), "Run inside a team worktree or give status the round folder")
    data = json.loads((folder / "team.json").read_text())
    base, count = data["base"], data["agents"]
    require(type(count) is int and count in ROUND_ROLES and isinstance(base, str)
            and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", base), "Invalid team.json")
    return base, ROUND_ROLES[count]


def check_member(folder, role, base):
    path = folder / role
    require(not path.is_symlink() and (path / ".git").is_file() and common(path) == common(ROOT),
            f"Missing or unrelated worktree for {role}")
    require(git(path, "branch", "--show-current") == branch(folder, role), f"Wrong branch for {role}")
    head = git(path, "rev-parse", "HEAD")
    require(git(path, "merge-base", base, head) == base, f"{role} no longer descends from the base")
    return head


def wrong_owner(role, roles, paths):
    return sorted(name for owner, files in OWNERS.items()
                  if role != (owner if owner in roles else "core") for name in paths & files)


def read_note(folder, role):
    path = folder / f"{role}.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    require(isinstance(data, dict) and isinstance(data.get("head"), str)
            and isinstance(data.get("text"), str) and type(data.get("submit")) is bool,
            f"Invalid note for {role}")
    return data


def note(text, submit):
    folder, role = ROOT.parent, ROOT.name
    base, roles = load(folder)
    require(role in roles and text.strip(), "Write a short handoff from a team worktree")
    head = check_member(folder, role, base)
    if submit:
        require(role != "core" and not busy(ROOT), "Submit only a clean worker branch")
        core = check_member(folder, "core", base)
        fork = git(ROOT, "merge-base", core, head)
        require(fork != head, "No new commits to review")
        wrong = wrong_owner(role, roles, changes(ROOT, fork, head))
        require(not wrong, f"Shared paths belong to another role: {wrong}")
    require(check_member(folder, role, base) == head and not (submit and busy(ROOT)),
            "Worktree changed during handoff. Retry after checking the revision")
    receipt = {"head": head, "submit": submit, "text": text.strip()}
    with tempfile.NamedTemporaryFile("w", dir=folder, delete=False) as out:
        json.dump(receipt, out, ensure_ascii=False)
    os.replace(out.name, folder / f"{role}.json")
    print(role, head, "submitted for review" if submit else "progress saved")


def status(folder):
    base, roles = load(folder)
    print("Base", base)
    if any(not (folder / role / ".git").is_file() for role in roles):
        for role in roles:
            print(branch(folder, role), "present" if (folder / role / ".git").is_file() else "MISSING")
        raise ValueError("Incomplete round. Inspect git worktree list and recover missing roles at the base")
    heads = {r: check_member(folder, r, base) for r in roles}
    core = heads["core"]
    paths = {}
    lines = []
    warnings = []
    seen = {}
    for role, head in heads.items():
        path = folder / role
        fork = git(path, "merge-base", head, core)
        msg = read_note(folder, role)
        dirty = busy(path)
        seen[role] = dirty, msg
        if dirty:
            state = "WORKING"
        elif role == "core":
            state = "INTEGRATION"
        elif head == fork:
            state = "BASE" if head == base else "ANCESTOR"
        elif msg.get("head") == head and msg.get("submit") is True:
            state = "REVIEW"
        else:
            state = "UNSUBMITTED"
        lines.append(f"{role:12} {head}  {state}")
        if msg:
            tag = "stale" if msg["head"] != head or (dirty and msg["submit"]) else "note"
            lines.append(f"  {tag}: {msg['text']}")
        if role != "core":
            paths[role] = changes(path, fork, head)
            for name in wrong_owner(role, roles, paths[role]):
                warnings.append(f"owner mismatch {role}: {name!r}")
            # Exclude changes already shared via prior merges in either direction.
            for name in sorted(paths[role] & changes(folder / "core", fork, core)):
                warnings.append(f"overlap core / {role}: {name!r}")
    for a, b in itertools.combinations(roles[1:], 2):
        for name in sorted(paths[a] & paths[b]):
            warnings.append(f"overlap {a} / {b}: {name!r}")
    for role, head in heads.items():
        require(check_member(folder, role, base) == head
                and (busy(folder / role), read_note(folder, role)) == seen[role],
                f"{role} changed during inspection. Retry status")
    print(*lines, sep="\n")
    for item in warnings:
        print("CHECK", item)
    return int(bool(warnings))


def brief(anchors, revision, local=False):
    """Keep the caller's code in place and use one revision for both documents."""
    current = git(ROOT, "branch", "--show-current")
    head = git(ROOT, "rev-parse", "HEAD")
    team = re.fullmatch(r"team/([a-z0-9][a-z0-9-]{0,39})/([a-z]+)(?:[-/].+)?", current)
    if team and not any(team[2] in roles for roles in ROUND_ROLES.values()):
        team = None
    # Frozen Lab branches predate the current plan. Only explicit round tags count.
    if not team:
        team = re.fullmatch(r"experiments/iv-(r[0-9]+)-.+", current)
    if team and not local and revision is None:
        revision = f"refs/heads/team/{team[1]}/core"
        require(git(ROOT, "for-each-ref", "--format=%(refname)", revision) == revision,
                "Missing round Core branch. Use --at <commit> or --local explicitly")
    commit = (git(ROOT, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}")
              if revision is not None else None)
    selected = list(dict.fromkeys(anchors or ("first", "team")))
    sections = {}
    for name in ("RECOMP-PLAN.md", "fold8/STATUS.md"):
        doc = (git(ROOT, "show", f"{commit}:{name}") if commit
               else (ROOT / name).read_text(encoding="utf-8"))
        parts = re.split(r'^<a id="([^"\n]+)"></a>\s*$', doc, flags=re.MULTILINE)
        for key, body in zip(parts[1::2], parts[2::2]):
            if key in selected:
                require(key not in sections, f"Ambiguous section: {key}")
                sections[key] = f"{name}#{key}\n{body.strip()}"
    missing = [key for key in selected if key not in sections]
    require(not missing, "Unknown section: " + ", ".join(missing))
    print(f"Code {current or 'detached'} @ {head}")
    print(f"Context {revision} @ {commit}" if commit else "Context local working tree")
    if team and not anchors and not local:
        # A branch tip identifies source, never the active package or its settings.
        tips = git(ROOT, "for-each-ref", "--sort=-committerdate", "--count=3",
                   "--format=%(refname:short)@%(objectname:short)",
                   f"refs/heads/experiments/iv-{team[1]}-*")
        if tips:
            print("Experiment sources (verify the tested build separately)", *tips.splitlines())
        data = git(ROOT, "config", "--local", "--default", "", "--get", "librecity.research")
        if data:
            print("Local research directory", data)
    print("\n\n".join(sections[key] for key in selected))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    view = commands.add_parser("brief", help="read plan and log sections by anchor")
    view.add_argument("anchors", nargs="*", help="default: first team")
    source = view.add_mutually_exclusive_group()
    source.add_argument("--at", help="pin the plan and evidence to a commit instead of round Core")
    source.add_argument("--local", action="store_true", help="read the current working tree")
    init = commands.add_parser("start", help="preview a new round from clean HEAD")
    init.add_argument("folder", type=Path)
    init.add_argument("--agents", choices=ROUND_ROLES, type=int, default=4,
                      help="3 includes core, runtime and graphics. 4 adds performance (default). "
                           "5 combines rage and scenarios in benchmarks. 6 gives each its own worktree.")
    init.add_argument("--apply", action="store_true", help="create worktrees and local branches")
    board = commands.add_parser("status", help="show current heads, handoffs and overlaps")
    board.add_argument("folder", nargs="?", type=Path, default=ROOT.parent)
    record = commands.add_parser("note", help="save a local progress or review note for this worktree")
    record.add_argument("text", help="checks and skips, dependencies, next step or rollback")
    record.add_argument("--submit", action="store_true", help="offer this exact worker commit for review")
    args = parser.parse_args()
    try:
        require(not any(k in os.environ for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                                                   "GIT_COMMON_DIR")), "Use a normal Git environment")
        if args.action == "brief":
            brief(args.anchors, args.at, args.local)
        elif args.action == "note":
            note(args.text, args.submit)
        else:
            folder = args.folder.expanduser()
            require(not folder.is_symlink(), "Choose a real directory")
            if args.action == "start":
                start(folder.resolve(), args.agents, args.apply)
            else:
                return status(folder.resolve())
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())

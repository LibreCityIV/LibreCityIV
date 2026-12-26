"""Check an F10 exit or two successive Fold8 launches in app-scoped logcat -v threadtime."""
import argparse
from collections import deque
from pathlib import Path
import re

EVENT = re.compile(r"\b(\d+)\s+\d+\s+([VDIWEF])\s+"
                   r"(GTA4Fold8|GTA4JNI|GTA4Native|GTA4Adreno|libc|AndroidRuntime)\s*:\s*(.+)")
VERIFIED = "Verified GTAIV.exe SHA-256=9432ec0c4cf02234f027f4a216ae2d640237ae1d6fb3ee6180d423d7a5574c7e"
FRAME = re.compile(r"\[(?:FOLD8|RP6)_TELEM\] frame=[1-9]\d*\b")
STEPS = (("GTA4Fold8", "F10 stop requested"),
         ("GTA4JNI", "WM_CLOSE requested"),
         ("GTA4Fold8", "WM_CLOSE dispatch"),
         ("GTA4JNI", "Guest returned, starting teardown"),
         ("GTA4JNI", "Game thread teardown complete"),
         ("GTA4Fold8", "STOP_COMPLETE Stopped cleanly"))


def check_session(events, restart):
    started = dispatched = frames = False
    step = 0
    for level, tag, message in events:
        event = tag, message
        if tag in ("libc", "AndroidRuntime"):
            if level in "EF" and message.startswith(("Fatal signal", "FATAL EXCEPTION")):
                raise ValueError(f"Process crashed during exit: {message}")
            continue
        if message.startswith(("WM_CLOSE timeout", "WM_QUIT timeout")):
            raise ValueError(f"{message.split()[0]} timeout, guest exit escalation requested")
        if level in "EF" or (message.startswith("STOP_COMPLETE") and event != STEPS[-1]):
            raise ValueError(f"{tag} error: {message}")
        if restart:
            if tag == "GTA4JNI" and message.startswith("Game thread started ("):
                if started:
                    raise ValueError("Repeated game thread start without fresh EXE verification")
                started = True
            if tag == "GTA4JNI" and started and message.startswith("Dispatching guest entry "):
                dispatched = True
            if tag == "GTA4JNI" and dispatched and FRAME.match(message):
                frames = True
            if event == STEPS[0] and not frames:
                raise ValueError("Missing game start, entry dispatch or positive frame count before F10")
            if event in STEPS and (step == len(STEPS) or event != STEPS[step]):
                raise ValueError(f"Unexpected stop event: {message}")
        if step < len(STEPS) and event == STEPS[step]:
            step += 1
    if step != len(STEPS):
        raise ValueError(f"Missing event for the latest session: {STEPS[step][1]}")


def verify(lines, restart=False, *, cold_restart=False):
    if restart and cold_restart:
        raise ValueError("Choose only one type of restart")
    restart = restart or cold_restart
    sessions = deque(maxlen=2 if restart else 1)
    for line in lines:
        match = EVENT.search(line)
        if not match:
            continue
        pid, level, tag, message = match.groups()
        if tag not in ("GTA4Fold8", "GTA4JNI") and level not in "EF":
            continue
        message = message.strip()
        started = tag == "GTA4JNI" and message.startswith("Game thread started (")
        if restart:
            boundary = tag == "GTA4Fold8" and message.startswith("Verified GTAIV.exe SHA-256=")
            # A truncated newer start must not leave the old pair eligible.
            if started and (not sessions or sessions[-1][0] != pid):
                boundary = True
        else:
            boundary = started or (tag, message) == STEPS[0]
        if boundary:
            sessions.append((pid, line.strip(), []))
        if sessions and sessions[-1][0] == pid:
            sessions[-1][2].append((level, tag, message))
    if restart:
        if len(sessions) != 2 or sessions[0][1] == sessions[1][1]:
            raise ValueError("Need two distinct verified launches")
        if cold_restart and sessions[0][0] == sessions[1][0]:
            raise ValueError("Need distinct Android PIDs for a cold restart")
        if not cold_restart and sessions[0][0] != sessions[1][0]:
            raise ValueError("Different Android PIDs across launches")
    if not sessions:
        raise ValueError("Missing F10 stop request")
    for number, (_, _, events) in enumerate(sessions, 1):
        try:
            if restart and events[0][2] != VERIFIED:
                raise ValueError("Missing or unexpected GTAIV.exe digest")
            check_session(events, restart)
        except ValueError as error:
            if restart:
                raise ValueError(f"Launch {number}: {error}") from error
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--restart", action="store_true", help="Require two complete launches in one PID")
    modes.add_argument("--cold-restart", action="store_true",
                       help="Require two complete launches in different Android processes")
    args = parser.parse_args()
    try:
        with args.log.open(encoding="utf-8", errors="replace") as src:
            verify(src, args.restart, cold_restart=args.cold_restart)
    except (OSError, ValueError) as error:
        parser.exit(1, f"STOP NOT CONFIRMED: {error}\n")
    if args.cold_restart:
        print("PASS: verified launches, frames and clean F10 exits in two Android processes")
    elif args.restart:
        print("PASS: two verified launches, frames and clean F10 exits in one Android process")
    else:
        print("PASS: F10, WM_CLOSE dispatch, guest return, thread teardown and return to launcher")

"""Synthetic stop-log tests. No device or game inputs."""
import unittest

from launch_stop import STEPS, VERIFIED, verify


def line(tag, text, pid=456):
    return f"12-22 00:01:02.345 {pid:5}  1234 I {tag:<8}: {text}"


class StopTests(unittest.TestCase):
    def test_complete(self):
        verify([line(*entry) for entry in STEPS])

    def test_missing_dispatch(self):
        complete = [line(*entry) for entry in STEPS]
        with self.assertRaisesRegex(ValueError, "WM_CLOSE dispatch"):
            verify(complete[:2] + complete[3:])

    def test_native_crash_during_teardown(self):
        complete = [line(*entry) for entry in STEPS]
        crash = "12-22 00:01:02.345 456 1234 F libc    : Fatal signal 11 (SIGSEGV)"
        with self.assertRaisesRegex(ValueError, "crashed"):
            verify(complete[:4] + [crash])
        verify(complete + [crash.replace("456", "654")])
        verify(complete[:4] + [crash] + complete)

    def test_truncated_or_mixed_sessions(self):
        complete = [line(*entry) for entry in STEPS]
        for extra in ([complete[0]], [line("GTA4JNI", "Game thread started (dir=demo)")],
                      complete[:2] + [line(*STEPS[2], pid=987)] + complete[3:]):
            with self.assertRaisesRegex(ValueError, "Missing event"):
                verify(complete + extra)

    def test_escalation_is_not_normal_exit(self):
        for marker in ("WM_CLOSE", "WM_QUIT"):
            entries = [line(*entry) for entry in STEPS]
            entries.insert(3, line("GTA4JNI", f"{marker} timeout: requesting guest shutdown"))
            with self.assertRaisesRegex(ValueError, marker + " timeout.*escalation"):
                verify(entries)
            verify(entries + [line(*entry) for entry in STEPS])


def launch(number, pid=456):
    events = [("GTA4Fold8", VERIFIED),
              ("GTA4JNI", "Game thread started (dir=demo)"),
              ("GTA4JNI", "Dispatching guest entry 0178922B"),
              ("GTA4JNI", "[FOLD8_TELEM] frame=23 fps=30.00"), *STEPS]
    return [line(tag, text, pid).replace("00:01:02", f"00:0{number}:02") for tag, text in events]


class RestartTests(unittest.TestCase):
    def test_require_new_process_for_cold_restart(self):
        first, second = launch(1), launch(2, 987)
        verify(first + second, cold_restart=True)
        for entries in (first + launch(2), first[:-1] + second, first + second[1:],
                        first + second[:-1], first + second + launch(3, 987)):
            with self.assertRaises(ValueError):
                verify(entries, cold_restart=True)

    def test_pre_cleanup_logs(self):
        old = [row.replace("FOLD8_TELEM", "RP6_TELEM") for row in launch(1) + launch(2)]
        verify(old, restart=True)

    def test_only_latest_pair(self):
        verify(launch(0)[:-1] + launch(1) + launch(2), restart=True)
        with self.assertRaisesRegex(ValueError, "Launch 2"):
            verify(launch(1) + launch(2) + launch(3)[:-1], restart=True)

    def test_need_distinct_launches_same_pid(self):
        for entries in (launch(1), launch(1) + launch(1), launch(1) + launch(2, 987),
                        launch(1) + launch(2) + launch(3, 987)[1:]):
            with self.assertRaises(ValueError):
                verify(entries, restart=True)

    def test_each_launch_needs_its_own_frames_and_stop(self):
        for index in range(len(launch(1))):
            for number in (1, 2):
                first, second = launch(1), launch(2)
                del (first if number == 1 else second)[index]
                with self.subTest(launch=number, index=index), self.assertRaises(ValueError):
                    verify(first + second, restart=True)

    def test_no_frames_before_f10(self):
        first = launch(1)
        first[3] = first[3].replace("frame=23", "frame=0")
        first.insert(5, launch(1)[3])
        with self.assertRaisesRegex(ValueError, "frame"):
            verify(first + launch(2), restart=True)

    def test_digest_and_foreign_events(self):
        second = launch(2)
        second[0] = second[0][:-1] + "0"
        with self.assertRaisesRegex(ValueError, "digest"):
            verify(launch(1) + second, restart=True)
        first = launch(1)
        first[3] = launch(1, 987)[3]
        with self.assertRaisesRegex(ValueError, "frame"):
            verify(first + launch(2), restart=True)

    def test_errors_on_either_launch(self):
        for error in (line("GTA4JNI", "WM_CLOSE timeout: requesting guest shutdown"),
                      line("GTA4JNI", "load failed").replace(" I ", " E "),
                      line("libc", "Fatal signal 11").replace(" I ", " F "),
                      line("AndroidRuntime", "FATAL EXCEPTION: main").replace(" I ", " E ")):
            for number in (1, 2):
                first, second = launch(1), launch(2)
                (first if number == 1 else second).insert(4, error)
                with self.assertRaisesRegex(ValueError, f"Launch {number}"):
                    verify(first + second, restart=True)


if __name__ == "__main__":
    unittest.main()

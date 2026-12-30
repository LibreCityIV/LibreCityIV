"""Test the real Mac host lock across processes, without an actual session or GPU."""
import fcntl
from pathlib import Path
import selectors
import subprocess
import tempfile
import unittest

SOURCE = r"""
#include "session_lock.h"
#include <iostream>
int main(int argc, char **argv) {
    if (argc != 3) return 2;
    visual_session::Admission claim;
    int limit = std::stoi(argv[2]);
    for (;;) {
        int n = claim.attempt(argv[1], limit);
        if (n >= 0) {
            std::cout << n << std::endl;
            std::cin.get();
            return 0;
        }
        if (!limit) return 3;
        usleep(10000);
    }
}
"""


class Session(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.binary = Path(temp.name)/"session"
        headers = Path(__file__).resolve().parents[2]/"host_pc/visual"
        subprocess.run(["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        "-I", headers, "-x", "c++", "-", "-o", cls.binary],
                       check=True, input=SOURCE, text=True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def start(self, limit):
        child = subprocess.Popen([self.binary, self.root, str(limit)], text=True,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        def clean():
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
            child.stdin.close()
            child.stdout.close()
        self.addCleanup(clean)
        return child

    def slot(self, child, waiting=False):
        with selectors.DefaultSelector() as sel:
            sel.register(child.stdout, selectors.EVENT_READ)
            ready = sel.select(.2 if waiting else 5)
            if waiting:
                self.assertFalse(ready)
                self.assertIsNone(child.poll())
                return
            self.assertTrue(ready)
        return int(child.stdout.readline())

    def release(self, child):
        child.stdin.close()
        self.assertEqual(child.wait(timeout=5), 0)

    def test_limit_crash_and_legacy(self):
        for limit in (2, 3, 4):
            workers = [self.start(limit) for _ in range(limit)]
            self.assertEqual(sorted(self.slot(w) for w in workers), list(range(limit)))
            wait = self.start(limit)
            self.slot(wait, waiting=True)
            self.assertEqual(self.start(0).wait(timeout=5), 3)
            dead = workers.pop()
            dead.kill()
            dead.wait(timeout=5)
            self.assertLess(self.slot(wait), limit)
            for w in workers + [wait]:
                self.release(w)

    def test_legacy_and_exclusive(self):
        with (self.root/"gta4-visual-session.lock").open("a+") as legacy:
            fcntl.flock(legacy, fcntl.LOCK_EX)
            first = self.start(2)
            self.slot(first, waiting=True)
        self.assertEqual(self.slot(first), 0)
        single = self.start(1)
        self.slot(single, waiting=True)
        later = self.start(2)
        self.slot(later, waiting=True)
        self.release(first)
        self.assertEqual(self.slot(single), 0)
        self.slot(later, waiting=True)
        self.release(single)
        self.assertEqual(self.slot(later), 0)

    def test_differing_limits_and_cancellation(self):
        a = self.start(2)
        self.assertEqual(self.slot(a), 0)
        b = self.start(4)
        self.assertEqual(self.slot(b), 1)
        c = self.start(4)
        self.slot(c, waiting=True)
        c.kill()
        c.wait(timeout=5)
        d = self.start(4)
        self.slot(d, waiting=True)
        self.release(a)
        self.assertEqual(self.slot(d), 0)
        e = self.start(4)
        self.assertEqual(self.slot(e), 2)
        narrow = self.start(2)
        self.release(d)
        self.slot(narrow, waiting=True)
        self.release(e)
        self.assertEqual(self.slot(narrow), 0)


if __name__ == "__main__":
    unittest.main()

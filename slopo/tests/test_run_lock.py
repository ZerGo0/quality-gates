import io
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr
from pathlib import Path


SLOPO_PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SLOPO_PROJECT))

from run_lock import LockPathError, exclusive_lock


class RunLockTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.lock_file = self.root / "slopo.lock"

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_serializes_two_processes(self) -> None:
        events = self.root / "events.txt"
        first_command = "\n".join(
            (
                "import sys, time",
                f"sys.path.insert(0, {str(SLOPO_PROJECT)!r})",
                "from pathlib import Path",
                "from run_lock import exclusive_lock",
                f"events = Path({str(events)!r})",
                f"with exclusive_lock(Path({str(self.lock_file)!r})):",
                "    events.write_text('first-start\\n')",
                "    time.sleep(0.4)",
                "    events.open('a').write('first-end\\n')",
            )
        )
        first = subprocess.Popen(
            [sys.executable, "-c", first_command],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            self._wait_for(events)
            waiting_message = io.StringIO()
            with redirect_stderr(waiting_message), exclusive_lock(self.lock_file):
                with events.open("a") as stream:
                    stream.write("second\n")
            first_stdout, first_stderr = first.communicate(timeout=5)
        finally:
            if first.poll() is None:
                first.terminate()
                first.communicate(timeout=5)

        self.assertEqual(first.returncode, 0, first_stdout + first_stderr)
        self.assertIn(
            "SlopO is already running; waiting for it to finish.",
            waiting_message.getvalue(),
        )
        self.assertEqual(events.read_text(encoding="utf-8"), "first-start\nfirst-end\nsecond\n")

    def test_rejects_a_symlink_lock_file(self) -> None:
        target = self.root / "target.lock"
        target.write_text("", encoding="utf-8")
        self.lock_file.symlink_to(target)

        with self.assertRaisesRegex(LockPathError, "Lock file is not a regular file"):
            with exclusive_lock(self.lock_file):
                pass

    def test_rejects_a_missing_lock_directory(self) -> None:
        with self.assertRaisesRegex(LockPathError, "Lock directory is missing"):
            with exclusive_lock(self.root / "missing" / "slopo.lock"):
                pass

    def _wait_for(self, path: Path) -> None:
        deadline = time.monotonic() + 5
        while not path.exists():
            if time.monotonic() >= deadline:
                self.fail("First locked process did not start in time.")
            time.sleep(0.01)


if __name__ == "__main__":
    unittest.main()

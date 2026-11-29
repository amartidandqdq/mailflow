"""Offline backup contract tests. Run: python3 -m unittest discover -s tests -v."""
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "backup.sh"
DOCKER = """#!/bin/sh
case "$*" in
  'exec mailflow-postgres sh -c '*)
    case "$FAKE_MODE" in
      dump-failure) exit 1;;
      empty) exit 0;;
      dump-hang) sleep 60;;
      dump-slow) sleep 2; printf 'fake-dump';;
      *) printf 'fake-dump';;
    esac;;
  'exec -i mailflow-postgres pg_restore --list')
    input=$(cat)
    [ "$input" = fake-dump ] || exit 1
    case "$FAKE_MODE" in
      invalid)
        echo "pg_restore: erreur: entree non reconnue" >&2
        exit 1;;
      no-tables) printf 'archive header only';;
      *) printf '123; 0 123 TABLE DATA public messages postgres\\n';;
    esac;;
  *) echo "Unexpected Docker call" >&2; exit 99;;
esac
"""
DF = """#!/bin/sh
printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\\n'
printf '/dev/fake 1000000 500000 %s 50%% /\\n' "${FAKE_FREE_KB:-999999999}"
"""
# Harmless host utilities the script may call; nothing else is on its PATH.
UTILS = ("sh bash date mkdir touch chmod rm mv ls head tail cat grep awk "
         "wc stat flock timeout xargs sleep printf basename dirname readlink")


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mailflow-backup-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        # The script keeps its dumps next to itself, whatever HOME is.
        self.script = self.root / "mailflow" / "backup.sh"
        self.script.parent.mkdir()
        shutil.copyfile(SCRIPT, self.script)
        self.dumps = self.root / "mailflow" / "backups"
        self.dumps.mkdir()
        (self.root / "home").mkdir()
        bin_dir = self.root / "bin"
        utils = self.root / "utils"
        bin_dir.mkdir()
        utils.mkdir()
        docker = bin_dir / "docker"
        docker.write_text(DOCKER)
        docker.chmod(0o700)
        df = bin_dir / "df"
        df.write_text(DF)
        df.chmod(0o700)
        for name in UTILS.split():
            target = shutil.which(name)
            self.assertIsNotNone(target, f"utilitaire manquant : {name}")
            (utils / name).symlink_to(target)
        # Fresh environment (no leak from the real session), temp HOME,
        # PATH limited to the fake commands and the harmless utilities.
        self.env = {"HOME": str(self.root / "home"), "PATH": f"{bin_dir}:{utils}",
                    "FAKE_MODE": "success"}

    def seed(self):
        for i in range(9):
            path = self.dumps / f"mailflow-auto-2026010{i + 1}-0330.dump"
            path.write_text("old dump")
            os.utime(path, (100 + i, 100 + i))
        for name in ("pre-failback.dump", "mailflow-20260101-1200.dump"):
            (self.dumps / name).write_text("manual dump")

    def run_backup(self, mode="success", extra_env=None):
        env = {**self.env, "FAKE_MODE": mode}
        if extra_env:
            env.update(extra_env)
        return subprocess.run(["sh", str(self.script)], env=env,
                              capture_output=True, text=True, timeout=10)

    def log(self):
        return (self.dumps / "backup.log").read_text()

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.dumps.iterdir()
                if p.name not in ("backup.log", ".backup.lock")}

    def test_success_verifies_rotates_and_preserves_manual_dumps(self):
        self.seed()
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stderr)
        automatic = list(self.dumps.glob("mailflow-auto-*.dump"))
        self.assertEqual(len(automatic), 7)
        self.assertFalse((self.dumps / "mailflow-auto-20260101-0330.dump").exists())
        self.assertEqual((self.dumps / "pre-failback.dump").read_text(), "manual dump")
        self.assertEqual((self.dumps / "mailflow-20260101-1200.dump").read_text(), "manual dump")
        output = next(p for p in automatic if p.read_text() == "fake-dump")
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        self.assertIn(" OK ", self.log())
        self.assertFalse(list(self.dumps.glob("*.tmp")))

    def test_failures_leave_previous_backups_untouched(self):
        self.seed()
        before = self.snapshot()
        for mode in ("dump-failure", "empty", "invalid", "no-tables"):
            with self.subTest(mode=mode):
                result = self.run_backup(mode)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(before, self.snapshot())
                self.assertIn("ECHEC", self.log())

    def test_log_is_owner_only_even_when_pre_existing(self):
        self.seed()
        log = self.dumps / "backup.log"
        log.write_text("ancienne ligne\n")
        os.chmod(log, 0o664)
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(log.stat().st_mode & 0o777, 0o600)

    def test_concurrent_run_fails_visibly(self):
        self.seed()
        lock = self.dumps / ".backup.lock"
        lock.write_text("")
        handle = os.open(lock, os.O_RDWR)
        self.addCleanup(os.close, handle)
        fcntl.flock(handle, fcntl.LOCK_EX)
        before = self.snapshot()
        result = self.run_backup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ECHEC", self.log())
        self.assertIn("deja en cours", self.log())
        self.assertEqual(before, self.snapshot())

    def test_concurrent_run_keeps_the_running_dump(self):
        self.seed()
        lock = self.dumps / ".backup.lock"
        lock.write_text("")
        handle = os.open(lock, os.O_RDWR)
        self.addCleanup(os.close, handle)
        fcntl.flock(handle, fcntl.LOCK_EX)
        # The run holding the lock writes mailflow-auto-<minute>.dump.tmp;
        # a run started in the same minute computes the same name.
        now = time.time()
        running = [self.dumps / f"mailflow-auto-{time.strftime('%Y%m%d-%H%M', time.localtime(t))}.dump.tmp"
                   for t in (now, now + 60)]
        for path in running:
            path.write_text("dump in progress")
        result = self.run_backup()
        self.assertNotEqual(result.returncode, 0)
        for path in running:
            self.assertTrue(path.exists(), path.name)

    def test_docker_exec_has_a_timeout(self):
        self.seed()
        result = self.run_backup("dump-hang", {"TMO": "1"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pg_dump a echoue", self.log())
        self.assertFalse(list(self.dumps.glob("*.tmp")))

    def test_tmp_removed_on_interruption(self):
        self.seed()
        before = self.snapshot()
        proc = subprocess.Popen(["sh", str(self.script)],
                                env={**self.env, "FAKE_MODE": "dump-slow"},
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
        proc.terminate()
        self.assertEqual(proc.wait(timeout=15), 1)
        self.assertFalse(list(self.dumps.glob("*.tmp")))
        self.assertEqual(before, self.snapshot())

    def test_pg_restore_error_lands_in_log(self):
        self.seed()
        result = self.run_backup("invalid")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ECHEC", self.log())
        self.assertIn("pg_restore: erreur: entree non reconnue", self.log())

    def test_insufficient_disk_space_aborts_before_dump(self):
        self.seed()
        before = self.snapshot()
        result = self.run_backup("success", {"FAKE_FREE_KB": "1000"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("espace disque insuffisant", self.log())
        self.assertEqual(before, self.snapshot())

    def test_free_space_must_hold_twice_the_last_dump(self):
        last = self.dumps / "mailflow-auto-20260101-0330.dump"
        with open(last, "wb") as f:
            f.truncate(60 * 1024 * 1024)
        result = self.run_backup("success", {"FAKE_FREE_KB": str(110 * 1024)})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("espace disque insuffisant", self.log())
        result = self.run_backup("success", {"FAKE_FREE_KB": str(130 * 1024)})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rotation_never_removes_newest_previous_dump(self):
        self.seed()
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.dumps / "mailflow-auto-20260109-0330.dump").exists())
        self.assertEqual(len(list(self.dumps.glob("mailflow-auto-*.dump"))), 7)


if __name__ == "__main__":
    unittest.main()

"""Offline backup contract tests. Run: python3 -m unittest discover -s tests -v."""
import fcntl
import os
import subprocess
import time
import unittest

from sandbox import make_sandbox

DOCKER = """#!/bin/sh
case "$*" in
  'exec mailflow-postgres sh -c '*)
    case "$FAKE_MODE" in
      dump-failure) exit 1;;
      empty) exit 0;;
      dump-hang) sleep 60;;
      dump-slow) : > "$DUMP_STARTED"; sleep 2; printf 'fake-dump';;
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
UTILITIES = ("sh bash date mkdir touch chmod rm mv ls head tail cat grep awk "
             "wc stat flock timeout xargs sleep printf basename dirname readlink").split()


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.root, self.script, path = make_sandbox(
            self, "backup.sh", "mailflow/backup.sh",
            {"docker": DOCKER, "df": DF}, UTILITIES)
        self.dumps = self.root / "mailflow" / "backups"
        self.dumps.mkdir()
        (self.root / "home").mkdir()
        # HOME elsewhere: the script must keep its dumps next to itself.
        self.env = {"HOME": str(self.root / "home"), "PATH": path,
                    "DUMP_STARTED": str(self.root / "dump-started")}

    def seed(self):
        for i in range(9):
            path = self.dumps / f"mailflow-auto-2026010{i + 1}-0330.dump"
            path.write_text("old dump")
            os.utime(path, (100 + i, 100 + i))
        for name in ("pre-failback.dump", "mailflow-20260101-1200.dump"):
            (self.dumps / name).write_text("manual dump")

    def run_backup(self, mode="success", extra_env=None):
        env = {**self.env, "FAKE_MODE": mode, **(extra_env or {})}
        return subprocess.run(["sh", str(self.script)], env=env,
                              capture_output=True, text=True, timeout=10)

    def log(self):
        return (self.dumps / "backup.log").read_text()

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.dumps.iterdir()
                if p.name not in ("backup.log", ".backup.lock")}

    def hold_lock(self):
        lock = self.dumps / ".backup.lock"
        lock.write_text("")
        handle = os.open(lock, os.O_RDWR)
        self.addCleanup(os.close, handle)
        fcntl.flock(handle, fcntl.LOCK_EX)

    def test_success_keeps_the_seven_newest_automatic_dumps_and_every_manual_one(self):
        self.seed()
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stderr)
        new = [p for p in self.dumps.glob("mailflow-auto-*.dump") if p.read_text() == "fake-dump"]
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0].stat().st_mode & 0o777, 0o600)
        self.assertEqual(
            sorted(p.name for p in self.dumps.glob("*.dump") if p != new[0]),
            sorted(["mailflow-20260101-1200.dump", "pre-failback.dump"]
                   + [f"mailflow-auto-2026010{d}-0330.dump" for d in range(4, 10)]))
        self.assertIn(" OK ", self.log())
        self.assertFalse(list(self.dumps.glob("*.tmp")))

    def test_each_failure_is_logged_and_leaves_previous_backups_untouched(self):
        self.seed()
        before = self.snapshot()
        reasons = {
            "dump-failure": "pg_dump a echoue",
            "empty": "dump vide",
            "invalid": "pg_restore: erreur: entree non reconnue",
            "no-tables": "dump sans donnees de table",
        }
        for mode, reason in reasons.items():
            with self.subTest(mode=mode):
                result = self.run_backup(mode)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(before, self.snapshot())
                last = self.log().splitlines()[-1]
                self.assertIn(" ECHEC ", last)
                self.assertIn(reason, last)

    def test_log_is_owner_only_even_when_pre_existing(self):
        self.seed()
        log = self.dumps / "backup.log"
        log.write_text("ancienne ligne\n")
        os.chmod(log, 0o664)
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(log.stat().st_mode & 0o777, 0o600)

    def test_concurrent_run_fails_visibly_and_keeps_the_running_dump(self):
        self.seed()
        self.hold_lock()
        # The run holding the lock writes mailflow-auto-<minute>.dump.tmp;
        # a run started in the same minute computes the same name.
        now = time.time()
        for t in (now, now + 60):
            name = time.strftime("mailflow-auto-%Y%m%d-%H%M.dump.tmp", time.localtime(t))
            (self.dumps / name).write_text("dump in progress")
        before = self.snapshot()
        result = self.run_backup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ECHEC sauvegarde deja en cours", self.log())
        self.assertEqual(before, self.snapshot())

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
        started = self.root / "dump-started"
        deadline = time.monotonic() + 5
        while not started.exists():
            self.assertLess(time.monotonic(), deadline, "le dump n'a pas démarré")
            time.sleep(0.01)
        proc.terminate()
        self.assertEqual(proc.wait(timeout=15), 1)
        self.assertFalse(list(self.dumps.glob("*.tmp")))
        self.assertEqual(before, self.snapshot())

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


if __name__ == "__main__":
    unittest.main()

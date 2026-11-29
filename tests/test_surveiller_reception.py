"""Offline tests for surveiller-reception.sh. Run: python3 -m unittest discover -s tests -v.

The script under test is copied into a temporary root and run with a minimal
environment: HOME points at the temp root, PATH holds only a directory of fake
commands (docker, logger) plus a directory of symlinks to harmless utilities,
and a fake telegram-alert.sh sits in the temp HOME. Nothing here touches the
real system, Docker or Telegram.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "surveiller-reception.sh"

DOMAIN = "outlook.example"
ACCOUNT = f"u***@{DOMAIN}"

NORMAL_LOG = """Backfill u***@gmail.example: no missing UIDs (135 in DB vs 135 on server)
WebSocket disconnected
Refreshing microsoft token for u***@outlook.example
"""

def dead_cycle(time):
    return "\n".join(
        f"2026-01-01T{time}.000000000Z Reconcile: could not open "
        f"{ACCOUNT}/Folder {i}: Connection not available"
        for i in range(1, 10)
    )

FAKE_DOCKER = """#!/bin/sh
if [ "$1" = inspect ]; then
  case "$3" in
    *StartedAt*) echo "$STARTED_AT"; exit 0;;
  esac
  case "$DOCKER_MODE" in
    no-container) exit 1;;
    stopped) echo false;;
    *) echo true;;
  esac
  exit 0
fi
case "$DOCKER_MODE" in
  healthy) printf '%s\\n' "$NORMAL_LOG";;
  dead) printf '%s\\n%s\\n%s\\n' "$NORMAL_LOG" "$DEAD_LOG" "$DEAD_LATER";;
  burst) printf '%s\\n%s\\n%s\\n' "$NORMAL_LOG" "$DEAD_LOG" "$DEAD_LOG";;
  blip) printf '%s\\n%s\\n' "$NORMAL_LOG" "$DEAD_LOG";;
  no-container) echo "Error: No such container: mailflow-backend" >&2; exit 1;;
  *) echo "Unexpected DOCKER_MODE" >&2; exit 99;;
esac
"""

FAKE_TELEGRAM = """#!/bin/sh
subject="ALERTE m720q"
while [ $# -gt 0 ]; do
  case "$1" in
    -s) subject="$2"; shift 2;;
    *) shift;;
  esac
done
{ printf 'SUBJECT: %s\\n' "$subject"; cat; printf '\\n'; } >> "$TELEGRAM_LOG"
[ "$SEND_MODE" = "send-failure" ] && exit 1
exit 0
"""

FAKE_LOGGER = """#!/bin/sh
printf '%s\\n' "$*" >> "$LOGGER_LOG"
"""

UTILITIES = ("bash", "basename", "cat", "date", "dirname", "grep", "mkdir",
             "readlink", "rm", "sort", "tr", "cut", "head", "tail")


class SurveillerReceptionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mailflow-reception-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

        # Copy of the script: its standby marker is looked up next to itself,
        # so the copy keeps the test away from the real repository.
        self.script = self.root / "surveiller-reception.sh"
        shutil.copyfile(SCRIPT, self.script)
        self.script.chmod(0o700)

        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        for name, content in (("docker", FAKE_DOCKER), ("logger", FAKE_LOGGER)):
            fake = bin_dir / name
            fake.write_text(content)
            fake.chmod(0o700)

        telegram = self.root / "telegram-alert.sh"
        telegram.write_text(FAKE_TELEGRAM)
        telegram.chmod(0o700)

        util_dir = self.root / "util"
        util_dir.mkdir()
        for name in UTILITIES:
            found = shutil.which(name)
            self.assertTrue(found, f"utilitaire manquant pour le bac à sable : {name}")
            (util_dir / name).symlink_to(found)

        self.telegram_log = self.root / "telegram.log"
        self.logger_log = self.root / "logger.log"
        self.state_dir = self.root / ".local" / "state" / "surveiller-reception"
        self.env = {
            "HOME": str(self.root),
            "PATH": f"{bin_dir}:{util_dir}",
            "DOCKER_MODE": "healthy",
            "SEND_MODE": "ok",
            "NORMAL_LOG": NORMAL_LOG,
            "DEAD_LOG": dead_cycle("10:00:00"),
            "DEAD_LATER": dead_cycle("11:00:00"),
            "TELEGRAM_LOG": str(self.telegram_log),
            "LOGGER_LOG": str(self.logger_log),
            "STARTED_AT": "2000-01-01T00:00:00Z",
        }

    def run_script(self, docker="healthy", send="ok", **extra_env):
        return subprocess.run(
            ["bash", str(self.script)],
            env={**self.env, "DOCKER_MODE": docker, "SEND_MODE": send, **extra_env},
            capture_output=True, text=True, timeout=10)

    def telegram_calls(self):
        if not self.telegram_log.exists():
            return []
        return self.telegram_log.read_text().strip("\n").split("\n\n")

    def test_healthy_logs_stay_silent(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.telegram_calls(), [])
        self.assertFalse(self.state_dir.exists())

    def test_isolated_cycle_stays_under_threshold(self):
        # One full dead cycle (9 folders) is a blip, not a persistent failure.
        result = self.run_script(docker="blip")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.telegram_calls(), [])

    def test_simultaneous_errors_from_one_domain_stay_silent(self):
        # Two accounts failing in the same pass reach the count, not the duration.
        result = self.run_script(docker="burst")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.telegram_calls(), [])

    def test_no_recovery_right_after_a_restart(self):
        self.assertEqual(self.run_script(docker="dead").returncode, 1)
        self.env["STARTED_AT"] = datetime.now(timezone.utc).isoformat()
        result = self.run_script(docker="healthy")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.telegram_calls()), 1)
        self.assertTrue((self.state_dir / f"{DOMAIN}.ts").exists())

    def test_stopped_container_is_not_a_recovery(self):
        self.assertEqual(self.run_script(docker="dead").returncode, 1)
        result = self.run_script(docker="stopped")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(len(self.telegram_calls()), 1)
        self.assertTrue((self.state_dir / f"{DOMAIN}.ts").exists())

    def test_dead_pool_alerts_once_with_domain_only(self):
        result = self.run_script(docker="dead")
        self.assertEqual(result.returncode, 1, result.stderr)
        calls = self.telegram_calls()
        self.assertEqual(len(calls), 1)
        self.assertIn("docker restart mailflow-backend", calls[0])
        self.assertIn(DOMAIN, calls[0])
        self.assertNotIn(ACCOUNT, calls[0])
        state = self.state_dir / f"{DOMAIN}.ts"
        self.assertTrue(state.exists())
        self.assertTrue(state.read_text().strip().isdigit())

    def test_dedup_blocks_second_alert_within_six_hours(self):
        self.assertEqual(self.run_script(docker="dead").returncode, 1)
        result = self.run_script(docker="dead")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.telegram_calls()), 1)

    def test_send_failure_writes_no_state(self):
        result = self.run_script(docker="dead", send="send-failure")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(len(self.telegram_calls()), 1)
        self.assertFalse(self.state_dir.exists())
        self.assertIn("envoi Telegram impossible", self.logger_log.read_text())

    def test_standby_marker_skips_the_check(self):
        (self.root / ".standby-active").write_text("")
        result = self.run_script(docker="no-container")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.telegram_calls(), [])

    def test_missing_container_outside_standby_fails(self):
        result = self.run_script(docker="no-container")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self.telegram_calls(), [])

    def test_every_impossible_check_reaches_syslog(self):
        cases = (("no-container", {}), ("healthy", {"STARTED_AT": "pas une date"}))
        for docker, extra in cases:
            with self.subTest(docker=docker, **extra):
                self.logger_log.unlink(missing_ok=True)
                result = self.run_script(docker=docker, **extra)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("contrôle impossible", self.logger_log.read_text())

    def test_dedup_message_follows_the_configured_delay(self):
        self.assertEqual(self.run_script(docker="dead", DEDUP_SECONDES="3600").returncode, 1)
        result = self.run_script(docker="dead", DEDUP_SECONDES="3600")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("moins de 1 h", result.stdout)

    def test_recovery_message_clears_state(self):
        self.assertEqual(self.run_script(docker="dead").returncode, 1)
        result = self.run_script(docker="healthy")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.telegram_calls()
        self.assertEqual(len(calls), 2)
        self.assertIn("normale", calls[1])
        self.assertFalse((self.state_dir / f"{DOMAIN}.ts").exists())


if __name__ == "__main__":
    unittest.main()

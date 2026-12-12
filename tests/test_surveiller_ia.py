"""Offline tests for surveiller-ia.sh. Run: python3 -m unittest discover -s tests -v.

HOME is the sandbox root, where a fake telegram-alert.sh records each message;
fake docker and logger replace the real ones. Nothing touches Docker or Telegram.
"""
import os
import shutil
import subprocess
import unittest

from sandbox import REPO, make_sandbox

ECHEC_JETON = "ECHEC AI provider error (401): mux_unauthorized"
ECHEC_MODELE = ("ECHEC AI provider error (404): The requested model is not available "
                "from the provider.")

# Le faux docker répond au test selon DOCKER_MODE ; l'argument -e est ignoré (le vrai script
# n'envoie que « OK » ou une ligne « ECHEC … »).
FAKE_DOCKER = """#!/bin/sh
if [ "$1" = inspect ]; then
  case "$DOCKER_MODE" in
    no-container) exit 1;;
    stopped) echo false;;
    *) echo true;;
  esac
  exit 0
fi
case "$DOCKER_MODE" in
  ok) echo OK;;
  echec-jeton) echo "$ECHEC_JETON";;
  echec-modele) echo "$ECHEC_MODELE";;
  both-broken) echo "$ECHEC_MODELE";;
  no-container) echo "Error: No such container: mailflow-backend" >&2; exit 1;;
  exec-failure) echo "boom" >&2; exit 1;;
  timeout) exec sleep 5;;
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

UTILITIES = ("bash", "cat", "cut", "date", "dirname", "grep", "head", "mkdir",
             "readlink", "rm", "sleep", "tail", "timeout")


class SurveillerIaTests(unittest.TestCase):
    def setUp(self):
        self.root, self.script, path = make_sandbox(
            self, "surveiller-ia.sh",
            {"docker": FAKE_DOCKER, "logger": FAKE_LOGGER}, UTILITIES)
        telegram = self.root / "telegram-alert.sh"
        telegram.write_text(FAKE_TELEGRAM)
        telegram.chmod(0o700)

        self.telegram_log = self.root / "telegram.log"
        self.logger_log = self.root / "logger.log"
        self.logger_log.touch()

        self.env = {
            "PATH": path,
            "HOME": str(self.root),
            "TELEGRAM_LOG": str(self.telegram_log),
            "LOGGER_LOG": str(self.logger_log),
            "ECHEC_JETON": ECHEC_JETON,
            "ECHEC_MODELE": ECHEC_MODELE,
            "DOCKER_MODE": "ok",
            "SEND_MODE": "send-ok",
        }
        self.state = self.root / ".local" / "state" / "surveiller-ia"

    def run_script(self, mode=None, **extra):
        env = dict(self.env)
        env["DOCKER_MODE"] = mode or env["DOCKER_MODE"]
        env.update({k: str(v) for k, v in extra.items()})
        return subprocess.run([str(self.script)], env=env, capture_output=True, text=True,
                              timeout=30)

    def messages(self):
        if not self.telegram_log.exists():
            return []
        return [chunk for chunk in self.telegram_log.read_text().split("\n\n") if chunk.strip()]

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_le_code_node_sort_sans_attendre_le_pool(self):
        # Le vrai code envoyé à node, avec un faux service qui garde la boucle d'événements
        # occupée comme le pool Postgres de MailFlow.
        code = (REPO / "surveiller-ia.sh").read_text().split("--input-type=module -e '", 1)[1]
        code = code.split("' 2>&1)", 1)[0]
        for attendu, corps in (("OK", ""), ("ECHEC boom", 'throw new Error("boom")')):
            service = self.root / f"service-{attendu[0]}.mjs"
            service.write_text("export async function testAiProvider() {"
                               f" setTimeout(() => {{}}, 60000); {corps} }}\n")
            result = subprocess.run(
                [shutil.which("node"), "--input-type=module", "-e",
                 code.replace("/app/src/services/aiProvider.js", service.as_uri())],
                capture_output=True, text=True, timeout=20)
            self.assertEqual((result.returncode, result.stdout), (0, attendu + "\n"))

    # --- cas nominaux -----------------------------------------------------

    def test_ok_sans_message(self):
        result = self.run_script("ok")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.messages(), [])
        self.assertIn("opérationnel", result.stdout)

    def test_un_echec_isole_n_alerte_pas(self):
        result = self.run_script("echec-jeton")
        self.assertEqual(result.returncode, 0, "un seul échec ne doit pas faire échouer le cron")
        self.assertEqual(self.messages(), [])
        self.assertIn("(1/2)", result.stdout)

    def test_panne_confirmee_alerte(self):
        self.run_script("echec-jeton")
        result = self.run_script("echec-jeton")
        self.assertEqual(result.returncode, 1)
        messages = self.messages()
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("ALERTE IA MailFlow", messages[0])
        self.assertIn("mux_unauthorized", messages[0])
        self.assertIn("2 échecs consécutifs", messages[0])

    def test_deux_echecs_non_consecutifs_puis_panne(self):
        self.run_script("echec-jeton")
        self.run_script("ok")  # remet le compteur à zéro
        self.run_script("echec-jeton")
        result = self.run_script("echec-jeton")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(self.messages()), 1)

    def test_un_seul_passage_suffit_si_confirmations_1(self):
        result = self.run_script("echec-modele", CONFIRMATIONS=1)
        self.assertEqual(result.returncode, 1)
        self.assertIn("model is not available", result.stdout)

    def test_erreur_404_modele_dans_le_message(self):
        self.run_script("echec-modele", CONFIRMATIONS=1)
        self.assertIn("The requested model is not available", self.messages()[0])

    # --- déduplication et retour à la normale -----------------------------

    def test_alerte_non_repetee(self):
        self.run_script("echec-jeton", CONFIRMATIONS=1)
        result = self.run_script("echec-jeton", CONFIRMATIONS=1)
        self.assertEqual(result.returncode, 0, "la déduplication ne doit pas relancer le cron")
        self.assertEqual(len(self.messages()), 1, "une seule alerte par période")
        self.assertIn("déjà signalée", result.stdout)

    def test_retour_a_la_normale_annonce_une_fois(self):
        self.run_script("echec-jeton", CONFIRMATIONS=1)
        result = self.run_script("ok")
        self.assertEqual(result.returncode, 0)
        messages = self.messages()
        self.assertEqual(len(messages), 2, messages)
        self.assertIn("retour à la normale", messages[1])
        # Un deuxième passage sain n'annonce plus rien.
        self.run_script("ok")
        self.assertEqual(len(self.messages()), 2)

    def test_echec_apres_retour_alerte_de_nouveau(self):
        self.run_script("echec-jeton", CONFIRMATIONS=1)
        self.run_script("ok")
        # Nouvelle panne plus tard : la déduplication est horaire, on la neutralise.
        result = self.run_script("echec-jeton", CONFIRMATIONS=1, DEDUP_SECONDES=0)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(self.messages()), 3)

    # --- bascule ----------------------------------------------------------

    def test_bascule_en_cours_skip(self):
        (self.root / ".standby-active").write_text("")
        result = self.run_script("echec-jeton")
        self.assertEqual(result.returncode, 0)
        self.assertIn("bascule", result.stdout)
        self.assertEqual(self.messages(), [])

    # --- contrôle impossible ---------------------------------------------

    def test_conteneur_absent_est_un_echec_de_controle(self):
        result = self.run_script("no-container")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.messages(), [])

    def test_docker_exec_en_echec_est_un_echec_de_controle(self):
        result = self.run_script("exec-failure")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.messages(), [])

    def test_timeout_est_traite_comme_un_echec_ia(self):
        result = self.run_script("timeout", DELAI_SECONDES=0.2, CONFIRMATIONS=1)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("pas de réponse", self.messages()[0])

    # --- robustesse -------------------------------------------------------

    def test_etat_illisible_ne_bloque_pas(self):
        self.state.mkdir(parents=True)
        (self.state / "etat").write_text("n'importe quoi\n")
        result = self.run_script("echec-jeton")
        self.assertEqual(result.returncode, 0)
        self.assertIn("(1/2)", result.stdout)

    def test_echec_envoi_telegram_journalise(self):
        result = self.run_script("echec-jeton", CONFIRMATIONS=1, SEND_MODE="send-failure")
        self.assertEqual(result.returncode, 1, "un échec d'envoi reste une alerte émise")
        self.assertIn("envoi Telegram impossible", self.logger_log.read_text())

    def test_aucun_secret_dans_la_sortie(self):
        """Le script ne doit jamais recopier de clé : MailFlow masque déjà ses erreurs."""
        result = self.run_script("echec-jeton", CONFIRMATIONS=1)
        sortie = result.stdout + result.stderr
        for interdit in ("Bearer", "ocx_", "apiKey"):
            self.assertNotIn(interdit, sortie)


if __name__ == "__main__":
    unittest.main()

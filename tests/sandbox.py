"""Throwaway root for running a repository script offline.

The root holds a copy of the script (scripts find their files next to
themselves, so the copy keeps the real repository out of reach), fake
commands, and symlinks to the harmless host utilities the script may call.
PATH is limited to those two directories.
"""
from pathlib import Path
import shutil
import tempfile

REPO = Path(__file__).resolve().parents[1]


def make_sandbox(test, script, copy_to, fakes, utilities):
    """Return (root, script copy, PATH) for a sandbox removed after `test`."""
    temp = tempfile.TemporaryDirectory(prefix="mailflow-test-")
    test.addCleanup(temp.cleanup)
    root = Path(temp.name)

    copy = root / copy_to
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REPO / script, copy)
    copy.chmod(0o700)

    bin_dir = root / "bin"
    bin_dir.mkdir()
    for name, content in fakes.items():
        fake = bin_dir / name
        fake.write_text(content)
        fake.chmod(0o700)

    util_dir = root / "util"
    util_dir.mkdir()
    for name in utilities:
        found = shutil.which(name)
        test.assertIsNotNone(found, f"utilitaire manquant : {name}")
        (util_dir / name).symlink_to(found)

    return root, copy, f"{bin_dir}:{util_dir}"

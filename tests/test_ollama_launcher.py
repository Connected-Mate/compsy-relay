import os
import shutil
import signal
import subprocess
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

from prompt_router.config import DEFAULT_CONFIG_PATH


ROOT = DEFAULT_CONFIG_PATH.parents[1]
LAUNCHER = ROOT / "bin" / "serve-local-ollama"


class OllamaLauncherTests(unittest.TestCase):
    def _fake_ollama_path(self, directory: Path) -> Path:
        fake = directory / "ollama"
        fake.write_text(
            textwrap.dedent(
                """\
                #!/usr/bin/env bash
                printf 'OLLAMA_NO_CLOUD:%s\\n' "$OLLAMA_NO_CLOUD"
                printf 'OLLAMA_REMOTES:%s\\n' "$OLLAMA_REMOTES"
                printf 'Ollama cloud disabled: %s\\n' "$RELAY_FAKE_CLOUD_STATUS"
                while true; do sleep 1; done
                """
            ),
            encoding="utf-8",
        )
        fake.chmod(0o755)
        return fake

    def _environment(self, fake_bin: Path, status: str) -> dict[str, str]:
        environment = os.environ.copy()
        environment["PATH"] = str(fake_bin) + os.pathsep + environment.get("PATH", "")
        environment["RELAY_FAKE_CLOUD_STATUS"] = status
        return environment

    def test_launcher_refuses_a_server_that_reports_cloud_enabled(self):
        with tempfile.TemporaryDirectory() as temporary:
            self._fake_ollama_path(Path(temporary))
            completed = subprocess.run(
                [str(LAUNCHER)],
                cwd=ROOT,
                env=self._environment(Path(temporary), "false"),
                text=True,
                capture_output=True,
                timeout=10,
                check=False,
            )
        self.assertEqual(completed.returncode, 3, completed.stdout + completed.stderr)
        self.assertIn("reported cloud features as enabled", completed.stderr)
        self.assertIn("OLLAMA_NO_CLOUD:true", completed.stderr)
        self.assertIn("OLLAMA_REMOTES:127.0.0.1", completed.stderr)

    def test_launcher_only_continues_after_a_true_cloud_disabled_log(self):
        with tempfile.TemporaryDirectory() as temporary:
            self._fake_ollama_path(Path(temporary))
            process = subprocess.Popen(
                [str(LAUNCHER)],
                cwd=ROOT,
                env=self._environment(Path(temporary), "true"),
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                time.sleep(0.7)
                process.send_signal(signal.SIGTERM)
                stdout, stderr = process.communicate(timeout=10)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate(timeout=10)
        self.assertIn("Verified local-only Ollama startup.", stdout, stderr)
        self.assertIn("OLLAMA_NO_CLOUD:true", stdout, stderr)
        self.assertIn("OLLAMA_REMOTES:127.0.0.1", stdout, stderr)
        self.assertEqual(stderr, "")

    def test_launcher_is_portable_bash_not_an_unavailable_shell_dependency(self):
        self.assertTrue(shutil.which("bash"))
        self.assertTrue(os.access(LAUNCHER, os.X_OK))

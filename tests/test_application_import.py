import subprocess
import sys
from unittest import TestCase


class ApplicationImportTests(TestCase):
    def test_main_application_imports_without_circular_dependency(self):
        result = subprocess.run(
            [sys.executable, "-c", "from main import app; print(app.title)"],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("FastAPI", result.stdout)

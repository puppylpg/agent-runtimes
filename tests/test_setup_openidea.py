"""单根项目树和独立解释器可以同时保留。"""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import project_support, setup_openidea


class OpenIDEASetupTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "agent runtimes"
        self.ide = self.root / ".openidea"
        self.projects = ["frameworks/agentscope", "sdks/claude-sdk"]
        for folder in self.projects:
            self.make_project(folder)

    def make_project(self, folder):
        python = self.root / folder / setup_openidea.PYTHON
        python.parent.mkdir(parents=True)
        python.touch()
        (self.root / folder / "pyproject.toml").touch()

    def configure(self):
        with patch.object(setup_openidea, "ROOT", self.root), redirect_stdout(StringIO()):
            setup_openidea.main()

    def test_one_root_with_separate_run_environments(self):
        self.configure()
        workspace = json.loads((self.ide / "workspace.json").read_text())
        self.assertEqual(workspace["projects"], ["."])
        runs = (self.ide / "run.toml").read_text().split("[[configurations]]")[1:]
        self.assertEqual(len(runs), 4)
        for mode in ("framework", "sdk", "demo"):
            entries = [run for run in runs if f'name = "agentscope / {mode}"' in run]
            self.assertEqual(len(entries), 1)
            entry = entries[0]
            self.assertIn(f'args = ["-m", "{mode}.main"]', entry)
            self.assertIn(f'module = "{mode}.main"', entry)
        for folder, count in zip(self.projects, [3, 1]):
            selected = [entry for entry in runs if f'cwd = "{folder}"' in entry]
            self.assertEqual(len(selected), count)
            python = json.dumps(str(self.root / folder / setup_openidea.PYTHON), ensure_ascii=False)
            for entry in selected:
                self.assertIn(f"command = {python}", entry)
            self.assertFalse((self.root / folder / ".openidea").exists())

    def test_upgrade_generated_preset_entry(self):
        self.configure()
        runs = self.ide / "run.toml"
        current = runs.read_text()
        previous = (
            current.replace("user:agentscope-sdk", "user:agentscope-preset")
            .replace("agentscope / sdk", "agentscope / preset")
            .replace("sdk.main", "preset.main")
        )
        _ = runs.write_text(previous)
        self.configure()
        self.assertEqual(runs.read_text(), current)

    def test_upgrade_adds_v1_with_its_own_interpreter(self):
        self.make_project("frameworks/openai-agents-sdk")
        self.configure()
        runs = self.ide / "run.toml"
        previous = runs.read_text()
        self.make_project(project_support.V1_PROJECT)
        with patch.object(project_support, "supports_v1", return_value=True):
            self.configure()
            current = runs.read_text()
            self.configure()
        self.assertEqual(runs.read_text(), current)
        self.assertTrue(current.startswith(previous))
        new_entry = current[len(previous):]
        self.assertEqual(new_entry.count("[[configurations]]"), 1)
        self.assertIn('name = "openai-agents-sdk-v1 / main"', new_entry)
        self.assertIn('cwd = "sdks/openai-agents-sdk-v1"', new_entry)
        self.assertIn('args = ["main.py"]', new_entry)
        python = self.root / project_support.V1_PROJECT / setup_openidea.PYTHON
        self.assertIn(f"interpreter = {setup_openidea.quote(str(python))}", new_entry)

    def test_unsupported_v1_does_not_require_an_environment(self):
        project = self.root / project_support.V1_PROJECT
        project.mkdir()
        (project / "pyproject.toml").touch()
        with patch.object(project_support, "supports_v1", return_value=False):
            self.configure()
        current = (self.ide / "run.toml").read_text()
        self.assertNotIn(project_support.V1_PROJECT, current)
        self.assertEqual(current.count("[[configurations]]"), 4)

    def test_upgrade_keeps_personal_files(self):
        self.ide.mkdir()
        workspace = self.ide / "workspace.json"
        settings = self.ide / "settings.toml"
        private = self.ide / "run.local.toml"
        old = {"version": 1, "name": self.root.name, "projects": [".", *self.projects]}
        workspace.write_text(json.dumps(old, indent=2) + "\n")
        settings.write_text('[editor]\ntabSize = 4\n')
        private.write_text('# personal\n')
        self.configure()
        self.assertEqual(json.loads(workspace.read_text())["projects"], ["."])
        runs = self.ide / "run.toml"
        runs.write_text('# custom\n')
        self.configure()
        self.assertEqual(runs.read_text(), '# custom\n')
        self.assertEqual(settings.read_text(), '[editor]\ntabSize = 4\n')
        self.assertEqual(private.read_text(), '# personal\n')

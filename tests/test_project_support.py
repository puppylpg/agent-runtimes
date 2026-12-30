"""v1 只在官方提供兼容 wheel 的平台加入离线检查。"""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

from scripts import project_support


class ProjectSupportTests(unittest.TestCase):
    def test_native_wheel_platforms(self):
        cases = [
            ("Darwin", "arm64", "11.0", True),
            ("Darwin", "x86_64", "15.0", False),
            ("Linux", "x86_64", "2.28", True),
            ("Linux", "aarch64", "2.39", True),
            ("Linux", "x86_64", "2.27", False),
            ("Linux", "x86_64", "", False),
            ("Windows", "AMD64", "", True),
            ("Windows", "ARM64", "", False),
        ]
        for system, machine, version, supported in cases:
            with self.subTest(system=system, machine=machine, version=version):
                with patch.object(project_support, "platform") as host:
                    host.system.return_value = system
                    host.machine.return_value = machine
                    host.mac_ver.return_value = (version, (), machine)
                    host.libc_ver.return_value = ("glibc" if version else "musl", version)
                    self.assertEqual(project_support.supports_v1(), supported)

    def check_commands(self, supported):
        root = Path(__file__).resolve().parents[1]
        output = StringIO()
        with (
            patch.object(project_support, "supports_v1", return_value=supported),
            patch("os.walk", side_effect=lambda path: [(path, [], ["main.py"])]),
            patch("subprocess.run") as run,
            redirect_stdout(output),
        ):
            runpy.run_module("scripts.check")
        commands = {}
        for call in run.call_args_list:
            project = call.kwargs["cwd"].relative_to(root).as_posix()
            commands.setdefault(project, []).append(call.args[0])
        return commands, output.getvalue()

    def test_check_commands_only_skip_unsupported_v1(self):
        all_projects, _ = self.check_commands(supported=True)
        others, output = self.check_commands(supported=False)
        v1 = all_projects.pop(project_support.V1_PROJECT)
        python = ["uv", "run", "--locked", "--no-sync", "python"]
        self.assertIn([*python, "main.py", "--check"], v1)
        self.assertIn([*python, "-m", "unittest", "discover"], v1)
        self.assertIn(f"跳过 {project_support.V1_PROJECT}", output)
        self.assertIn("frameworks/openai-agents-sdk", others)
        self.assertEqual(others, all_projects)

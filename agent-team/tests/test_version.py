"""Regression tests for release metadata and the CLI version flag."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from agent_team import __version__
from agent_team.constants import VERSION
import lint_agent_team
import sync_skill
import team


class VersionTests(unittest.TestCase):
    def test_version_without_setup(self):
        self.assertEqual(__version__, VERSION)
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, AGENT_TEAM_CONFIG=str(Path(tmp) / "config.json"), AGENT_TEAM_DATA=tmp)
            env.pop("AGENT_TEAM_ACTIVE", None)
            result = subprocess.run([sys.executable, str(ROOT / "scripts/team.py"), "--version"],
                                    env=env, cwd=tmp, text=True, capture_output=True, check=True)
            self.assertEqual(result.stdout.strip(), f"Agent Team {VERSION}")
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_contract_version_still_accepts_integer(self):
        args = team.build_parser().parse_args(["task", "adopt-contract", ".", "TASK-001", "FE", "--version", "2"])
        self.assertEqual(args.version, 2)

    def test_release_markers_and_installed_changelog(self):
        self.assertIn("CHANGELOG.md", sync_skill.FILES)
        self.assertEqual(lint_agent_team.check_versions(str(ROOT)), [])
        with mock.patch.object(lint_agent_team, "VERSION", "01.0.0"):
            errors = "\n".join(lint_agent_team.check_versions(str(ROOT)))
        for marker in ("MAJOR.MINOR.PATCH", "包版本", "CHANGELOG.md", "README.md", "操作手册.md"):
            self.assertIn(marker, errors)

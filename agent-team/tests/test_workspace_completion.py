"""Completion and recovery against disposable, detached Git worktrees."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

from git_fixture import fixture_directory, load_fixture_head

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import team
from agent_team import tasks, workspace
from agent_team.errors import TeamError


class WorkspaceCompletion(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(fixture_directory()))
        self.repo = root / "repo"
        self.repo.mkdir()
        self.enterContext(mock.patch.dict(os.environ, {
            "AGENT_TEAM_DATA": str(root / "data"), "AGENT_TEAM_CONFIG": str(root / "config.json")
        }))
        for key in list(os.environ):
            if key.startswith("GIT_"):
                del os.environ[key]
        self.git("init", "-q")
        (self.repo / "file").write_text("original")
        (self.repo / ".gitignore").write_text("runtime/\nnode_modules/\n")
        self.git("add", "-A")
        load_fixture_head(str(self.repo))
        self.folder = str(self.repo)
        self.tid = tasks.init_task(self.folder, title="fixture", requirement="cleanup", mode="light")["task_id"]
        self.args = (self.folder, self.tid)
        tasks.set_task_state(*self.args, "developing")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True)

    def cli(self, *args):
        parsed = team.build_parser().parse_args(args)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            (team.cmd_workspace if args[0] == "workspace" else team.cmd_task)(parsed)
        return json.loads(out.getvalue())

    def create(self, role="BE", integrate=True):
        work = Path(self.cli("workspace", "create", *self.args, role)["work_dir"])
        if integrate:
            (work / role).write_text("result")
            self.cli("workspace", "integrate", *self.args, role)
        return work

    def complete(self):
        return self.cli("task", "set-state", *self.args, "completed")

    def test_complete_preserves_repo_records_and_unrelated_worktrees(self):
        (self.repo / "user").write_text("unrelated")
        work = self.create()
        user_tree = self.repo.parent / "private"
        self.git("worktree", "add", "--detach", "-q", str(user_tree), "HEAD")
        (user_tree / "mine").write_text("mine")
        before = self.git("status", "--porcelain"), self.git("stash", "list")
        self.assertTrue(tasks.check_complete_live(*self.args)["can_complete"])
        tasks.render_delivery_report(*self.args)
        tasks.resume_check(*self.args)
        self.assertTrue(work.exists())
        self.assertEqual(self.complete()["workspace_history"][0]["status"], "cleaned")
        self.assertFalse(work.exists())
        self.assertEqual((user_tree / "mine").read_text(), "mine")
        self.assertEqual((self.repo / "BE").read_text(), "result")
        self.assertEqual(before, (self.git("status", "--porcelain"), self.git("stash", "list")))
        self.assertEqual(len(self.complete()["workspace_history"]), 1)
        self.assertIn("BE 已清理", tasks.render_delivery_report(*self.args))

    def test_unintegrated_and_staged_block_completion(self):
        work = self.create()
        (work / "new").write_text("unique")
        with self.assertRaises(TeamError):
            self.complete()
        subprocess.check_call(["git", "-C", str(work), "add", "new"])
        (work / "new").write_text("different")
        with self.assertRaises(TeamError):
            self.complete()
        self.assertEqual(self.cli("workspace", "cleanup-completed", self.folder)["summary"]["retained"], 1)
        self.assertTrue(work.exists())

    def test_role_isolation_and_read_only_preview(self):
        be = self.create()
        fe = self.create("FE")
        self.git("worktree", "lock", str(be))
        self.assertEqual(self.complete()["state"], "completed")
        self.assertFalse(fe.exists())
        self.assertTrue(be.exists())
        self.assertIn("已锁定", tasks.render_delivery_report(*self.args))
        self.git("worktree", "unlock", str(be))
        state = Path(tasks.task_dir(*self.args)) / "state.json"
        before = state.read_bytes()
        listing = self.cli("workspace", "list", self.folder)
        self.assertEqual(listing["summary"]["eligible"], 1)
        self.assertEqual(listing, self.cli("workspace", "cleanup-completed", self.folder, "--dry-run"))
        self.assertEqual(before, state.read_bytes())
        self.assertTrue(be.exists())
        self.assertEqual(self.cli("workspace", "cleanup-completed", self.folder)["summary"]["cleaned"], 1)
        self.assertFalse(be.exists())
        self.assertEqual(tasks.project_workspaces(self.folder, apply=True)["workspaces"], [])

    def test_unintegrated_record_and_changed_target_retained(self):
        be = self.create()
        fe = self.create("FE", integrate=False)
        (self.repo / "BE").write_text("changed by user")
        self.assertEqual(self.complete()["state"], "completed")
        self.assertTrue(be.exists() and fe.exists())
        self.assertIn("主项目与整合快照不一致", tasks.render_delivery_report(*self.args))
        self.assertEqual(tasks.project_workspaces(self.folder)["summary"]["retained"], 2)

    def test_active_reader_and_cleanup_only_ignored_file(self):
        be = self.create()
        tasks.acquire_dir_lease_unlocked(self.folder, str(be), write=False, task_id=self.tid,
                                         run_id="reader", role="TR", scene="review")
        self.assertIn("租约", self.complete()["workspace_history"][-1]["reason"])
        tasks.release_dir_lease_unlocked(self.folder, str(be), "reader", write=False)
        (be / "runtime").mkdir()
        (be / "runtime" / "unique").write_text("local data")
        self.assertEqual(tasks.project_workspaces(self.folder, apply=True)["summary"]["retained"], 1)
        self.assertTrue(be.exists())

    def test_evidence_and_owner_mismatch(self):
        work = self.create()
        with tasks.locked_task(*self.args) as (tdir, state, _):
            state["evidence"]["fixture"] = {"artifact_path": str(work / "BE")}
            tasks.save_task(tdir, state)
        self.assertIn("验收证据", self.complete()["workspace_history"][-1]["reason"])
        (work / workspace.WORKTREE_META_FILE).write_text("{}")
        self.assertIn("归属", self.complete()["workspace_history"][-1]["reason"])
        self.assertTrue(work.exists())

    def test_hidden_index_edits_and_git_operation_locks(self):
        work = self.create()
        self.git("worktree", "lock", str(work))
        self.complete()
        self.git("worktree", "unlock", str(work))
        git = ["git", "-C", str(work)]
        for flag in ("skip-worktree", "assume-unchanged"):
            subprocess.check_call([*git, "update-index", "--" + flag, "file"])
            (work / "file").write_text("invisible local edit")
            row = tasks.project_workspaces(self.folder, apply=True)["workspaces"][0]
            self.assertEqual(row["status"], "retained")
            self.assertIn("索引", row["reason"])
            self.assertEqual((work / "file").read_text(), "invisible local edit")
            (work / "file").write_text("original")
            subprocess.check_call([*git, "update-index", "--no-" + flag, "file"])
        admin = Path(subprocess.check_output([*git, "rev-parse", "--absolute-git-dir"], text=True).strip())
        (admin / "index.lock").touch()
        self.assertIn("锁文件", tasks.project_workspaces(self.folder)["workspaces"][0]["reason"])

    def test_post_remove_git_query_failure_is_recoverable(self):
        work = self.create()
        original = workspace._registration

        def unavailable(repo, root):
            if not work.exists():
                raise TeamError("list unavailable")
            return original(repo, root)

        with mock.patch.object(workspace, "_registration", side_effect=unavailable):
            self.assertEqual(self.complete()["workspace_history"][-1]["status"], "pending")
            self.assertIn("待核实", tasks.render_delivery_report(*self.args))
            gate = tasks.resume_check(*self.args)["completion_gate"]
            self.assertIn("待核实", str(gate["warnings"]))
            self.assertEqual(tasks.project_workspaces(self.folder)["summary"]["pending"], 1)
        self.assertFalse(work.exists())
        self.assertTrue(tasks.load_task(*self.args)[1]["workspaces"]["BE"]["cleanup_pending"])
        with mock.patch.object(tasks, "cleanup_isolated_workspace") as remove:
            self.assertFalse(tasks.project_workspaces(self.folder, apply=True)["errors"])
            remove.assert_not_called()
        state = tasks.load_task(*self.args)[1]
        self.assertEqual(state["state"], "completed")
        self.assertFalse(state["workspaces"])
        self.assertEqual(state["workspace_history"][-1]["status"], "cleaned")

    def test_pending_removal_does_not_hide_concurrent_edits_in_other_role(self):
        be = self.create()
        fe = self.create("FE")
        self.git("worktree", "lock", str(fe))
        original = workspace._registration

        def unavailable(repo, root):
            if Path(root) == be and not be.exists():
                (fe / "after").write_text("new")
                raise OSError("list unavailable")
            return original(repo, root)

        with mock.patch.object(workspace, "_registration", side_effect=unavailable):
            result = tasks.set_task_state(*self.args, "completed")
            self.assertNotEqual(result["state"], "completed")
            self.assertTrue(result["workspaces"]["BE"]["cleanup_pending"])
            gate = tasks.resume_check(*self.args)["completion_gate"]
            self.assertIn("未整合修改", str(gate["blockers"]))
            self.assertIn("待核实", tasks.render_delivery_report(*self.args))
        self.assertEqual((fe / "after").read_text(), "new")

    def test_recreated_rename_source_is_protected(self):
        work = self.create(integrate=False)
        subprocess.check_call(["git", "-C", str(work), "mv", "file", "renamed"])
        self.cli("workspace", "integrate", *self.args, "BE")
        self.assertFalse((self.repo / "file").exists())
        (self.repo / "file").write_text("restored")
        self.assertIn("主项目与整合快照不一致", self.complete()["workspace_history"][-1]["reason"])
        self.assertTrue(work.exists())

    def test_failed_worktree_add_can_retry(self):
        git = workspace._git

        def fail_add(folder, *args, **kwargs):
            if args[:2] == ("worktree", "add"):
                return subprocess.CompletedProcess(args, 1, stderr="add failed")
            return git(folder, *args, **kwargs)

        with mock.patch.object(workspace, "_git", side_effect=fail_add), self.assertRaisesRegex(TeamError, "add failed"):
            self.create()
        self.assertTrue(self.create(integrate=False).exists())

    def test_git_failure_no_recursive_fallback_and_interrupted_save(self):
        work = self.create()
        git = workspace._git

        def fail_remove(folder, *args, **kwargs):
            if args[:2] == ("worktree", "remove"):
                return subprocess.CompletedProcess(args, 1)
            return git(folder, *args, **kwargs)

        with mock.patch.object(workspace, "_git", side_effect=fail_remove), \
                mock.patch.object(workspace, "_remove_private_tree") as recursive:
            self.assertEqual(self.complete()["workspace_history"][-1]["status"], "retained")
            recursive.assert_not_called()
        self.assertTrue(work.exists())
        save = tasks.save_task

        def interrupt(tdir, state, **opts):
            if not state["workspaces"]:
                raise OSError("interrupted after removal")
            save(tdir, state, **opts)

        with mock.patch.object(tasks, "save_task", side_effect=interrupt), self.assertRaises(OSError):
            self.complete()
        self.assertFalse(work.exists())
        with mock.patch.object(tasks, "cleanup_isolated_workspace") as remove:
            self.assertEqual(self.complete()["workspace_history"][-1]["status"], "cleaned")
            remove.assert_not_called()

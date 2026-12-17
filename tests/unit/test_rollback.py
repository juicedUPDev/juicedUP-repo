"""Unit tests for multi-layer rollback and smoke-verification tooling."""

import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

repo_root = Path(__file__).resolve().parents[2]
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from scripts import rollback  # noqa: E402
from scripts import verify_live  # noqa: E402


def test_select_previous_render_deploy_picks_last_prior_deactivated():
    deploys = [
        {"deploy": {"id": "dep-new", "status": "live", "commit": {"id": "aaa111"}}},
        {
            "deploy": {
                "id": "dep-fail",
                "status": "build_failed",
                "commit": {"id": "bbb222"},
            }
        },
        {
            "deploy": {
                "id": "dep-prev",
                "status": "deactivated",
                "commit": {"id": "ccc333"},
            }
        },
    ]
    picked = rollback.select_previous_render_deploy(deploys)
    assert picked["id"] == "dep-prev"


def test_select_previous_render_deploy_errors_when_none_prior():
    deploys = [{"deploy": {"id": "dep-only", "status": "live"}}]
    with pytest.raises(RuntimeError):
        rollback.select_previous_render_deploy(deploys)


def test_select_previous_vercel_deployment_picks_second_ready():
    deployments = [
        {"uid": "dpl_err", "state": "ERROR"},
        {"uid": "dpl_curr", "state": "READY", "url": "curr.vercel.app"},
        {"uid": "dpl_prev", "state": "READY", "url": "prev.vercel.app"},
    ]
    picked = rollback.select_previous_vercel_deployment(deployments)
    assert picked["uid"] == "dpl_prev"


def test_render_rollback_dry_run_makes_no_post():
    mock_deploys = [
        {"deploy": {"id": "dep-2", "status": "live", "commit": {"id": "222"}}},
        {"deploy": {"id": "dep-1", "status": "deactivated", "commit": {"id": "111"}}},
    ]
    with patch.object(rollback, "_api_request", return_value=mock_deploys) as mock_req:
        plan = rollback.rollback_render("srv-123", "token", execute=False)
        assert plan["executed"] is False
        assert plan["target_deploy_id"] == "dep-1"
        assert mock_req.call_count == 1


def test_vercel_rollback_execute_assigns_alias():
    mock_list = {
        "deployments": [
            {"uid": "dpl_curr", "state": "READY", "url": "curr.vercel.app"},
            {"uid": "dpl_prev", "state": "READY", "url": "prev.vercel.app"},
        ]
    }
    with patch.object(
        rollback, "_api_request", side_effect=[mock_list, {"alias": "ejesse.com"}]
    ) as mock_req:
        res = rollback.rollback_vercel(
            project_id="prj_test",
            token="tok",
            team_id="team_test",
            alias_domain="ejesse.com",
            execute=True,
        )
        assert res["executed"] is True
        assert res["target_deployment_id"] == "dpl_prev"
        assert mock_req.call_count == 2
        assert mock_req.call_args_list[1].args[0] == "POST"


def test_git_rollback_restores_exact_tree_on_temp_repo(tmp_path: Path):
    def git(*args: str):
        return (
            subprocess.check_output(["git", *args], cwd=str(tmp_path)).decode().strip()
        )

    git("init")
    git("config", "user.email", "test@ejesse.com")
    git("config", "user.name", "Test Runner")
    git("config", "commit.gpgsign", "false")

    (tmp_path / "app.txt").write_text("v1-working\n", encoding="utf-8")
    git("add", ".")
    git("commit", "--no-gpg-sign", "-m", "v1 working")
    git("tag", "-a", "last-known-good", "-m", "v1")

    (tmp_path / "app.txt").write_text("v2-broken\n", encoding="utf-8")
    (tmp_path / "extra_broken.txt").write_text("bad\n", encoding="utf-8")
    git("add", ".")
    git("commit", "--no-gpg-sign", "-m", "v2 broken")

    dry = rollback.rollback_git("last-known-good", execute=False, cwd=tmp_path)
    assert dry["executed"] is False
    assert (tmp_path / "app.txt").read_text(encoding="utf-8") == "v2-broken\n"

    live = rollback.rollback_git("last-known-good", execute=True, cwd=tmp_path)
    assert live["executed"] is True
    assert live["rollback_branch"].startswith("rollback/to-last-known-good-")
    assert (tmp_path / "app.txt").read_text(encoding="utf-8") == "v1-working\n"
    assert not (tmp_path / "extra_broken.txt").exists()


def test_verify_live_rejects_unsafe_url_scheme():
    with pytest.raises(ValueError):
        verify_live._validate_url("file:///etc/passwd")

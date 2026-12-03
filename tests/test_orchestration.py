import asyncio
import logging

import pytest

import orchestration.targets as targets
from orchestration.jitter import human_jitter
from orchestration.runner import run_op


def test_package_imports():
    import orchestration  # noqa: F401


def test_active_targets_hh_no_feature(monkeypatch):
    monkeypatch.setattr(targets.pgconn, "list_users", lambda: [("A", "a"), ("B", "b")])
    assert targets.active_targets("hh") == ["a", "b"]


def test_active_targets_hh_feature_filter(monkeypatch):
    monkeypatch.setattr(targets.pgconn, "list_users", lambda: [("A", "a"), ("B", "b")])
    monkeypatch.setattr(
        targets.pgconn, "feature_enabled",
        lambda feat, account=None: account == "a",
    )
    assert targets.active_targets("hh", "apply") == ["a"]


def test_active_targets_unknown_platform_raises():
    with pytest.raises(ValueError):
        targets.active_targets("habr")


def test_human_jitter_zero_is_instant():
    asyncio.run(human_jitter(0))  # returns immediately, no error


def test_run_op_nonzero_raises(monkeypatch):
    import orchestration.runner as runner
    monkeypatch.setattr(runner, "get_run_logger", lambda: logging.getLogger("test"))
    with pytest.raises(RuntimeError):
        asyncio.run(run_op(["python", "-c", "import sys; sys.exit(3)"], "hh", "acct", timeout=30))


def test_run_op_success(monkeypatch):
    import orchestration.runner as runner
    monkeypatch.setattr(runner, "get_run_logger", lambda: logging.getLogger("test"))
    rc = asyncio.run(run_op(["python", "-c", "print('hi')"], "hh", "acct", timeout=30))
    assert rc == 0


def test_jobs_table_complete():
    from orchestration.flows import JOBS
    names = [j["name"] for j in JOBS]
    assert len(names) == len(set(names))  # имена уникальны
    for j in JOBS:
        assert j["command"] and isinstance(j["command"], list)
        assert j["cron"] and isinstance(j["cron"], str)


def test_build_deployments_filters_by_name():
    from orchestration.flows import build_deployments, JOBS
    deps = build_deployments({"refresh-token"})
    assert len(deps) == 1 and deps[0].name == "hh-refresh-token"
    assert len(build_deployments(None)) == len(JOBS)


@pytest.mark.parametrize('job,expected', [
    ('tg-crawl', ['8510841974']),
    ('apply-similar', ['a', 'b']), ('tg-channels', ['a', 'b'])])
def test_shared_crawlers_run_once_but_candidate_jobs_fan_out(monkeypatch, job, expected):
    from unittest.mock import AsyncMock, MagicMock
    import orchestration.flows as flows
    monkeypatch.setattr(flows, '_late_sec', lambda: 0)
    monkeypatch.setattr(flows, 'human_jitter', AsyncMock())
    monkeypatch.setattr(flows, 'active_targets', lambda *args: ['a', 'b'])
    task = MagicMock()
    monkeypatch.setattr(flows, 'run_target', task)
    asyncio.run(flows.dispatch.fn(job))
    assert [call.args[1] for call in task.with_options.return_value.submit.call_args_list] == expected

def test_group_auto_join_job_is_not_scheduled():
    from orchestration.flows import JOBS_BY_NAME
    assert 'tg-join-crawl' not in JOBS_BY_NAME


def test_group_crawler_cannot_join_chats():
    import ast
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / 'services' / 'tg_crawler_groups.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    assert not any(isinstance(node, ast.Attribute) and node.attr in {
        'JoinChannelRequest', 'ImportChatInviteRequest', 'join_chat'
    } for node in ast.walk(tree))

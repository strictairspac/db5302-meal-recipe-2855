"""验证 worker 领取任务时使用排队时刻固化的整版快照。

不调用 MySQL 专用的递归 SQL，只覆盖 enqueue/claim 的版本选择逻辑。
"""

import copy

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.models.tables import schema
from src.services import workflow
from src.services.domain import SPEC


def _bind(monkeypatch):
    test_engine = create_engine('sqlite://', connect_args={'check_same_thread': False},
                                poolclass=StaticPool)
    monkeypatch.setattr(settings, 'engine', test_engine)
    monkeypatch.setattr(workflow, 'engine', test_engine)
    from src.services import archives
    monkeypatch.setattr(archives, 'engine', test_engine)
    schema.create_all(test_engine)
    return test_engine


def test_claim_uses_snapshot_even_after_newer_version(monkeypatch):
    _bind(monkeypatch)
    case = workflow.make_case('快照档案', copy.deepcopy(SPEC['sample']), 'operator')
    run = workflow.enqueue(case['id'], 'operator')
    assert run['archive_version_no'] == 1

    # 排队之后又入库一个新版本。
    from src.services import archives
    draft = archives.checkout(case['id'], 'operator')
    edited = copy.deepcopy(draft['payload'])
    edited['batch'] = '排队后入库的新版'
    result = archives.submit(case['id'], 'tok-1', draft['base_version'], edited, 'operator')
    assert result['result_version'] == 2

    # worker 领取到的仍是排队时的 v1 整版，而不是最新 v2。
    run_id, token, payload = workflow.claim()
    assert run_id == run['id']
    assert payload['batch'] == SPEC['sample']['batch']

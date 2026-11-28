"""使用内存 SQLite 跑服务层与 API 测试，不依赖 MySQL/Redis。"""

import os
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

os.environ.setdefault('AUTH_KEY', 'test-key')
os.environ.setdefault('DB_DRIVER', 'sqlite')
os.environ.setdefault('DB_NAME', ':memory:')

from fastapi.testclient import TestClient  # noqa: E402

from src.config import settings  # noqa: E402
from src.models.tables import schema  # noqa: E402
from src.services.security import hash_password  # noqa: E402
from src.models.tables import users  # noqa: E402
from src.constants.workflow import Role  # noqa: E402
from src.services.domain import SPEC  # noqa: E402


@pytest.fixture()
def client(monkeypatch):
    # SQLite 内存库需要 StaticPool 才能在多个连接间共享同一份数据。
    from sqlalchemy.pool import StaticPool
    test_engine = create_engine(
        'sqlite://',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
    )
    monkeypatch.setattr(settings, 'engine', test_engine)

    # 缓存（Redis）在测试路径里允许失败，替换成内存假对象。
    class FakeCache:
        def ping(self):
            return True

        def lpush(self, *args):
            return 1

        def ltrim(self, *args):
            return True

    monkeypatch.setattr(settings, 'cache', FakeCache())

    # 让各服务模块引用同一个测试 engine 与假缓存（它们在导入时绑定了名字）。
    import src.services.workflow as workflow_service
    import src.services.archives as archive_service
    import src.services.security as security_service
    import src.routes.workflow as routes_module
    import src.controllers.workflow as controller_module
    import src.main as main_module
    for module in (workflow_service, archive_service, security_service,
                   routes_module, controller_module, main_module):
        monkeypatch.setattr(module, 'engine', test_engine)
    for module in (workflow_service, routes_module):
        monkeypatch.setattr(module, 'cache', FakeCache())

    schema.create_all(test_engine)
    with test_engine.begin() as conn:
        for role in Role:
            conn.execute(users.insert().values(username=role.value, role=role.value,
                                               password_hash=hash_password('pw')))

    from src.main import app
    # 关闭启动期种子与外部依赖。
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def token(client):
    resp = client.post('/login', json={'username': Role.OPERATOR, 'password': 'pw'})
    assert resp.status_code == 200
    return resp.json()['token']


@pytest.fixture()
def auth_headers(token):
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture()
def sample_case(client, auth_headers):
    resp = client.post('/cases', headers=auth_headers,
                       json={'title': '演示档案', 'payload': SPEC['sample']})
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.fixture()
def make_token():
    def _make():
        return uuid.uuid4().hex
    return _make

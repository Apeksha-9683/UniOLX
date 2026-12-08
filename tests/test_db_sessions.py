"""Pool behavior regression tests using simulated driver connections."""
import pytest
from backend.app import db

class Connection:
    def __init__(self):
        self.closed = self.broken = False
        self.calls = []
        self.commits = self.rollbacks = 0
        self.fail_setup = False
    def execute(self, sql, params=None):
        if self.fail_setup:
            self.fail_setup = False
            raise db.psycopg.OperationalError('stale session')
        self.calls.append((sql, params))
        return self
    def commit(self): self.commits += 1
    def rollback(self): self.rollbacks += 1
    def close(self): self.closed = True

@pytest.fixture
def sessions(monkeypatch):
    db.close_database_connections()
    connections = []
    def connect(url, **kwargs):
        conn = Connection(); connections.append(conn)
        assert kwargs['connect_timeout'] == 8
        assert kwargs['prepare_threshold'] is None
        return conn
    monkeypatch.setattr(db.psycopg, 'connect', connect)
    yield db.Database('postgresql://test'), connections
    db.close_database_connections()

def test_sequential_requests_share_session(sessions):
    database, created = sessions
    for _ in range(3):
        with database.connection() as c:
            c.execute('SELECT ? AS test', (1,))
    assert len(created) == 1
    assert created[0].commits == 3
    assert ('SELECT %s AS test', (1,)) in created[0].calls

def test_failed_operation_rolls_back_and_session_reused(sessions):
    database, created = sessions
    with pytest.raises(ValueError):
        with database.connection(): raise ValueError('test')
    with database.connection(): pass
    assert len(created) == 1 and created[0].rollbacks == 1

def test_stale_connection_replaced_before_application_query(sessions):
    database, created = sessions
    with database.connection(): pass
    created[0].fail_setup = True
    with database.connection() as c: c.execute('SELECT 1')
    assert len(created) == 2 and created[0].closed
    assert created[1].commits == 1

def test_no_retry_of_failed_application_statement(sessions):
    database, created = sessions
    with pytest.raises(db.psycopg.OperationalError):
        with database.connection() as c:
            created[0].fail_setup = True
            c.execute('INSERT INTO test VALUES (?)', (1,))
    assert len(created) == 1 and created[0].rollbacks == 1

def test_close_releases_cached_sessions(sessions):
    database, created = sessions
    with database.connection(): pass
    db.close_database_connections()
    assert created[0].closed


def test_successful_login_uses_one_database_session(monkeypatch):
    from contextlib import contextmanager
    from backend.app import main
    from backend.app.auth import hash_password, decode_token
    from backend.app.config import BackendSettings
    from backend.app.schemas import LoginRequest
    settings = BackendSettings(database_url='postgresql://test', jwt_secret='secret-' * 8, dev_mode=False)
    user = {'id': 'student', 'name': 'Student', 'email': 'student@bmsce.ac.in',
            'college_id': 'college', 'password_hash': hash_password('test-password'),
            'is_verified': 1, 'created_at': '2026-12-07'}
    calls = []
    class Fake:
        @contextmanager
        def connection(self):
            calls.append('connection')
            yield self
        def execute(self, sql, params):
            self.result = user if 'FROM users' in sql else {'name': 'BMS College', 'short_name': 'BMSCE'}
            return self
        def fetchone(self): return self.result
    fake = Fake()
    monkeypatch.setattr(main.Database, 'from_settings', lambda: fake)
    result = main.login(LoginRequest(email=user['email'], password='test-password'), settings)
    assert calls == ['connection']
    assert result.user['collegeShortName'] == 'BMSCE'
    assert 'password_hash' not in result.user
    assert decode_token(result.token, settings)['sub'] == user['id']

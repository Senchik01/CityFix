import os
import tempfile
from pathlib import Path

import pytest

os.environ['CITYFIX_DB'] = str(Path(tempfile.mkdtemp()) / 'test.sqlite3')
os.environ['CITYFIX_UPLOADS'] = str(Path(tempfile.mkdtemp()) / 'uploads')
os.environ['CITYFIX_ADMIN_PASSWORD'] = 'test-password'

from fastapi.testclient import TestClient
from main import app


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def admin_headers(client):
    r = client.post('/api/auth/login', json={'password': 'test-password'})
    assert r.status_code == 200
    return {'Authorization': f"Bearer {r.json()['token']}"}


def create_issue(client):
    r = client.post('/api/issues', data={
        'title': 'Broken bench', 'description': 'Bench is broken in the park.',
        'category': 'Other', 'latitude': '43.24', 'longitude': '76.95'
    })
    assert r.status_code == 201, r.text
    return r.json()


def test_user_can_list_and_create(client):
    assert client.get('/api/issues').status_code == 200
    issue = create_issue(client)
    assert issue['status'] == 'New'


def test_login_wrong_password(client):
    assert client.post('/api/auth/login', json={'password': 'wrong'}).status_code == 401


def test_login_ok_and_me(client):
    h = admin_headers(client)
    assert client.get('/api/auth/me', headers=h).status_code == 200
    assert client.get('/api/auth/me').status_code == 401


def test_status_change_requires_admin(client):
    issue = create_issue(client)
    url = f"/api/issues/{issue['id']}/status"
    assert client.patch(url, json={'status': 'Resolved'}).status_code == 401
    bad = {'Authorization': 'Bearer fake-token'}
    assert client.patch(url, json={'status': 'Resolved'}, headers=bad).status_code == 401


def test_admin_can_change_status(client):
    h = admin_headers(client)
    issue = create_issue(client)
    url = f"/api/issues/{issue['id']}/status"
    for status in ('Under Review', 'In Progress', 'Resolved'):
        r = client.patch(url, json={'status': status}, headers=h)
        assert r.status_code == 200 and r.json()['status'] == status
    assert client.patch(url, json={'status': 'Wrong'}, headers=h).status_code == 400
    assert client.patch('/api/issues/999999/status', json={'status': 'New'}, headers=h).status_code == 404


def test_delete_requires_admin(client):
    issue = create_issue(client)
    url = f"/api/issues/{issue['id']}"
    assert client.delete(url).status_code == 401
    h = admin_headers(client)
    assert client.delete(url, headers=h).status_code == 200
    assert all(i['id'] != issue['id'] for i in client.get('/api/issues').json())
    assert client.delete(url, headers=h).status_code == 404


def test_logout_invalidates_token(client):
    h = admin_headers(client)
    assert client.post('/api/auth/logout', headers=h).status_code == 200
    assert client.get('/api/auth/me', headers=h).status_code == 401

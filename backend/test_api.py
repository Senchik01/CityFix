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


def create_issue_at(client, title, category, latitude, longitude):
    r = client.post('/api/issues', data={
        'title': title, 'description': 'A community report for testing.',
        'category': category, 'latitude': str(latitude), 'longitude': str(longitude)
    })
    assert r.status_code == 201, r.text
    return r.json()


def test_user_can_list_and_create(client):
    assert client.get('/api/issues').status_code == 200
    issue = create_issue(client)
    assert issue['status'] == 'New'


def test_seeded_issues_have_initial_status_history(client):
    seeded = client.get('/api/issues').json()[-3:]
    assert len(seeded) == 3
    for issue in seeded:
        history = client.get(f"/api/issues/{issue['id']}/history")
        assert history.status_code == 200
        assert history.json()[0]['status'] == issue['status']


def test_create_rejects_whitespace_only_fields(client):
    data = {
        'title': '   ', 'description': 'A valid description.', 'category': 'Other',
        'latitude': '43.24', 'longitude': '76.95'
    }
    assert client.post('/api/issues', data=data).status_code == 422
    data['title'] = 'Valid title'
    data['description'] = '     '
    assert client.post('/api/issues', data=data).status_code == 422


def test_login_wrong_password(client):
    assert client.post('/api/auth/login', json={'password': 'wrong'}).status_code == 401


def test_login_requires_configured_password(client, monkeypatch):
    monkeypatch.setattr('main.ADMIN_PASSWORD', None)
    r = client.post('/api/auth/login', json={'password': 'anything'})
    assert r.status_code == 503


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


def test_community_confirmations_are_unique_and_removable(client):
    issue = create_issue(client)
    url = f"/api/issues/{issue['id']}/confirmations/seen"
    voter = 'browser-voter-000001'

    first = client.put(url, json={'voter_id': voter})
    assert first.status_code == 200
    assert first.json()['seen_count'] == 1
    assert first.json()['user_seen'] is True

    repeated = client.put(url, json={'voter_id': voter})
    assert repeated.json()['seen_count'] == 1
    assert client.put(f"/api/issues/{issue['id']}/confirmations/fixed",
                      json={'voter_id': voter}).json()['fixed_count'] == 1
    assert client.delete(url, params={'voter_id': voter}).json()['seen_count'] == 0
    assert client.put('/api/issues/999999/confirmations/seen',
                      json={'voter_id': voter}).status_code == 404


def test_confirmation_rejects_malformed_browser_ids(client):
    issue = create_issue(client)
    url = f"/api/issues/{issue['id']}/confirmations/seen"
    assert client.put(url, json={'voter_id': 'not a valid browser id'}).status_code == 422
    assert client.get('/api/issues', params={'voter_id': 'not a valid browser id'}).status_code == 422


def test_nearby_same_category_reports_are_grouped(client):
    first = create_issue_at(client, 'Road crack one', 'Road', 0, 0)
    second = create_issue_at(client, 'Road crack two', 'Road', 0.0005, 0)
    other_category = create_issue_at(client, 'Broken lamp', 'Lighting', 0.0005, 0)

    reports = {item['id']: item for item in client.get('/api/issues').json()}
    assert reports[first['id']]['duplicate_group_id'] == reports[second['id']]['duplicate_group_id']
    assert reports[first['id']]['duplicate_count'] == 2
    assert reports[other_category['id']]['duplicate_group_id'] is None
    assert reports[first['id']]['priority_score'] == (
        reports[first['id']]['seen_count'] * 2 + reports[first['id']]['open_days']
        + (10 if reports[first['id']]['urgent'] else 0)
    )


def test_admin_review_queue_prioritizes_confirmed_open_reports(client):
    unconfirmed = create_issue_at(client, 'Open drain', 'Road', 0, 0)
    confirmed = create_issue_at(client, 'Blocked crossing', 'Sidewalk', 1, 1)
    client.put(f"/api/issues/{confirmed['id']}/confirmations/seen",
               json={'voter_id': 'queue-voter-00000001'})

    response = client.get('/api/admin/review-queue', headers=admin_headers(client))
    assert response.status_code == 200
    queued_ids = [item['id'] for item in response.json()]
    assert queued_ids.index(confirmed['id']) < queued_ids.index(unconfirmed['id'])
    assert all(item['status'] != 'Resolved' for item in response.json())
    assert client.get('/api/admin/review-queue').status_code == 401


def test_hotspots_include_confirmed_unresolved_clusters(client):
    first = create_issue_at(client, 'Crossing issue one', 'Road', 0, 0)
    second = create_issue_at(client, 'Crossing issue two', 'Waste', 0.001, 0)
    for issue, voter in ((first, 'hotspot-voter-000001'), (second, 'hotspot-voter-000002')):
        assert client.put(f"/api/issues/{issue['id']}/confirmations/seen",
                          json={'voter_id': voter}).status_code == 200

    hotspots = client.get('/api/hotspots').json()
    hotspot = next(item for item in hotspots if set(item['issue_ids']) == {first['id'], second['id']})
    assert hotspot['report_count'] == 2
    assert hotspot['confirmations'] == 2

    headers = admin_headers(client)
    client.patch(f"/api/issues/{first['id']}/status", json={'status': 'Resolved'}, headers=headers)
    hotspots = client.get('/api/hotspots').json()
    assert all(first['id'] not in item['issue_ids'] for item in hotspots)


def test_status_history_records_changes_without_duplicate_events(client):
    issue = create_issue(client)
    headers = admin_headers(client)
    url = f"/api/issues/{issue['id']}/status"
    assert client.get(f"/api/issues/{issue['id']}/history").json()[0]['status'] == 'New'

    client.patch(url, json={'status': 'Under Review'}, headers=headers)
    client.patch(url, json={'status': 'Under Review'}, headers=headers)
    client.patch(url, json={'status': 'Resolved'}, headers=headers)
    history = client.get(f"/api/issues/{issue['id']}/history")
    assert history.status_code == 200
    assert [event['status'] for event in history.json()] == ['New', 'Under Review', 'Resolved']
    assert client.get('/api/issues/999999/history').status_code == 404


def test_resolution_photo_requires_admin_and_resolved_status(client):
    issue = create_issue(client)
    url = f"/api/issues/{issue['id']}/resolution-photo"
    png = bytes.fromhex('89504e470d0a1a0a')

    assert client.post(url, files={'image': ('proof.png', png, 'image/png')}).status_code == 401
    headers = admin_headers(client)
    assert client.post(url, headers=headers,
                       files={'image': ('proof.png', png, 'image/png')}).status_code == 409
    client.patch(f"/api/issues/{issue['id']}/status", json={'status': 'Resolved'}, headers=headers)
    uploaded = client.post(url, headers=headers,
                           files={'image': ('proof.png', png, 'image/png')})
    assert uploaded.status_code == 200
    assert uploaded.json()['resolution_photo_url'].startswith('/uploads/')
    history = client.get(f"/api/issues/{issue['id']}/history").json()
    assert history[-1]['photo_url'] == uploaded.json()['resolution_photo_url']


def test_linked_duplicates_share_status_and_can_be_unlinked(client):
    primary = create_issue_at(client, 'Broken crossing', 'Road', 43.2, 76.9)
    duplicate = create_issue_at(client, 'Crossing is damaged', 'Road', 43.3, 76.9)
    url = f"/api/admin/issues/{primary['id']}/duplicates/{duplicate['id']}"

    assert client.post(url).status_code == 401
    headers = admin_headers(client)
    assert client.post(url, headers=headers).status_code == 200
    linked = {item['id']: item for item in client.get('/api/issues').json()}
    assert linked[primary['id']]['linked_issue_ids'] == [duplicate['id']]
    assert linked[duplicate['id']]['linked_issue_ids'] == [primary['id']]

    changed = client.patch(f"/api/issues/{primary['id']}/status",
                           json={'status': 'In Progress'}, headers=headers)
    assert changed.status_code == 200
    reports = {item['id']: item for item in client.get('/api/issues').json()}
    assert reports[primary['id']]['status'] == reports[duplicate['id']]['status'] == 'In Progress'
    assert client.get(f"/api/issues/{duplicate['id']}/history").json()[-1]['status'] == 'In Progress'

    assert client.delete(url, headers=headers).status_code == 200
    unlinked = {item['id']: item for item in client.get('/api/issues').json()}
    assert unlinked[primary['id']]['linked_issue_ids'] == []


def test_people_can_follow_and_unfollow_reports(client):
    issue = create_issue(client)
    voter = 'follow-voter-00000001'
    url = f"/api/issues/{issue['id']}/follow"

    followed = client.put(url, json={'voter_id': voter})
    assert followed.status_code == 200
    assert followed.json()['following'] is True
    assert client.put(url, json={'voter_id': voter}).status_code == 200
    assert client.get('/api/follows', params={'voter_id': voter}).json() == [issue['id']]
    assert client.get('/api/issues', params={'voter_id': voter}).json()[0]['user_following'] is True
    assert client.delete(url, params={'voter_id': voter}).json()['following'] is False
    assert client.get('/api/follows', params={'voter_id': voter}).json() == []


def test_followed_updates_feed_includes_status_and_comment_changes(client):
    issue = create_issue(client)
    voter = 'updates-voter-000001'
    client.put(f"/api/issues/{issue['id']}/follow", json={'voter_id': voter})
    client.post(f"/api/issues/{issue['id']}/comments", json={
        'voter_id': voter, 'body': 'The obstruction is still here.'
    })
    headers = admin_headers(client)
    client.patch(f"/api/issues/{issue['id']}/status", json={'status': 'Under Review'}, headers=headers)

    updates = client.get('/api/updates', params={'voter_id': voter})
    assert updates.status_code == 200
    assert {event['type'] for event in updates.json()} == {'status', 'comment'}
    assert all(event['issue_id'] == issue['id'] for event in updates.json())
    assert client.get('/api/updates', params={'voter_id': 'invalid'}).status_code == 422


def test_community_comments_are_validated_and_admin_moderated(client):
    issue = create_issue(client)
    url = f"/api/issues/{issue['id']}/comments"
    voter = 'comment-voter-000001'

    assert client.post(url, json={'voter_id': voter, 'body': '   '}).status_code == 422
    created = client.post(url, json={'voter_id': voter, 'body': '  Still blocked today.  '})
    assert created.status_code == 201
    comment = created.json()
    assert comment['body'] == 'Still blocked today.'
    assert client.get(url).json() == [comment]
    assert client.delete(f"{url}/{comment['id']}").status_code == 401
    headers = admin_headers(client)
    assert client.delete(f"{url}/{comment['id']}", headers=headers).status_code == 200
    assert client.get(url).json() == []


def test_admin_trends_include_weekly_report_counts(client):
    create_issue_at(client, 'Weekly road report', 'Road', 10, 10)
    create_issue_at(client, 'Weekly waste report', 'Waste', 11, 11)
    response = client.get('/api/admin/analytics/trends?weeks=4', headers=admin_headers(client))

    assert response.status_code == 200
    assert len(response.json()) == 4
    current_week = response.json()[-1]
    assert current_week['total'] >= 2
    assert current_week['categories']['Road'] >= 1
    assert current_week['categories']['Waste'] >= 1
    assert client.get('/api/admin/analytics/trends').status_code == 401

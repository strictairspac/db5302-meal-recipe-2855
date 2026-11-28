"""档案版本化、领稿、交稿、幂等与展算快照的端到端测试。"""

import copy

from src.services.domain import SPEC


def checkout(client, headers, case_id):
    resp = client.post(f'/cases/{case_id}/checkout', headers=headers, json={})
    assert resp.status_code == 200, resp.text
    return resp.json()


def submit(client, headers, case_id, token, base_version, payload, message=''):
    return client.post(f'/cases/{case_id}/submissions', headers=headers, json={
        'client_token': token, 'base_version': base_version,
        'payload': payload, 'message': message,
    })


def test_create_case_produces_version_one(client, auth_headers, sample_case):
    versions = client.get(f"/cases/{sample_case['id']}/versions",
                          headers=auth_headers).json()
    assert [row['version_no'] for row in versions] == [1]
    assert versions[0]['payload'] == SPEC['sample']


def test_clean_submission_creates_new_version(client, auth_headers, sample_case, make_token):
    case_id = sample_case['id']
    draft = checkout(client, auth_headers, case_id)
    edited = copy.deepcopy(draft['payload'])
    edited['batch'] = '改名后的批次'

    resp = submit(client, auth_headers, case_id, make_token(),
                  draft['base_version'], edited)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body['status'] == 'accepted'
    assert body['result_version'] == 2

    head = client.get(f'/cases/{case_id}/versions/2', headers=auth_headers).json()
    assert head['payload']['batch'] == '改名后的批次'


def test_conflicting_submission_is_fully_rejected(client, auth_headers, sample_case, make_token):
    case_id = sample_case['id']

    # 第一份交稿先入库（改库存，取整数避免 JSON 浮点表示差异）。
    first = checkout(client, auth_headers, case_id)
    payload_a = copy.deepcopy(first['payload'])
    payload_a['ingredients'][0]['stock'] = 50
    ok = submit(client, auth_headers, case_id, make_token(), first['base_version'], payload_a)
    assert ok.json()['status'] == 'accepted'

    # 第二份仍基于 v1，把同一栏改成另一个值。
    stale = checkout_at_version(client, auth_headers, case_id, 1)
    payload_b = copy.deepcopy(stale['payload'])
    payload_b['ingredients'][0]['stock'] = 99
    rejected = submit(client, auth_headers, case_id, make_token(), 1, payload_b)
    assert rejected.status_code == 200
    body = rejected.json()
    assert body['status'] == 'rejected'
    assert body['result_version'] is None
    assert body['conflicts']
    assert any(c['栏位'] == 'stock' for c in body['conflicts'])

    # 退回不产生新版本。
    versions = client.get(f'/cases/{case_id}/versions', headers=auth_headers).json()
    assert [row['version_no'] for row in versions] == [2, 1]
    # 档案页面能查到退回原因。
    overview = client.get(f'/cases/{case_id}/archive', headers=auth_headers).json()
    rejected_rows = [row for row in overview['submissions'] if row['status'] == 'rejected']
    assert rejected_rows and rejected_rows[0]['conflicts']


def checkout_at_version(client, headers, case_id, version):
    resp = client.post(f'/cases/{case_id}/checkout', headers=headers,
                       json={'version': version})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_successful_retry_returns_same_version_without_new_one(client, auth_headers,
                                                               sample_case, make_token):
    case_id = sample_case['id']
    draft = checkout(client, auth_headers, case_id)
    edited = copy.deepcopy(draft['payload'])
    edited['menu'][0]['servings'] = 130
    token = make_token()

    first = submit(client, auth_headers, case_id, token, draft['base_version'], edited)
    assert first.json()['result_version'] == 2
    # 网络重试：同令牌、同内容再交一次。
    retry = submit(client, auth_headers, case_id, token, draft['base_version'], edited)
    body = retry.json()
    assert body['status'] == 'accepted'
    assert body['result_version'] == 2
    assert body['replayed'] is True

    versions = client.get(f'/cases/{case_id}/versions', headers=auth_headers).json()
    assert [row['version_no'] for row in versions] == [2, 1]


def test_rejected_retry_replays_same_reasons(client, auth_headers, sample_case, make_token):
    case_id = sample_case['id']
    draft = checkout(client, auth_headers, case_id)
    broken = copy.deepcopy(draft['payload'])
    broken['components'].append({'parent': 'C01', 'component': 'NOPE', 'qty': 1})
    token = make_token()

    first = submit(client, auth_headers, case_id, token, draft['base_version'], broken)
    assert first.json()['status'] == 'rejected'
    retry = submit(client, auth_headers, case_id, token, draft['base_version'], broken)
    assert retry.json()['status'] == 'rejected'
    assert retry.json()['replayed'] is True
    assert retry.json()['conflicts'] == first.json()['conflicts']


def test_concurrent_disjoint_edits_both_land(client, auth_headers, sample_case, make_token):
    case_id = sample_case['id']
    draft_a = checkout(client, auth_headers, case_id)
    draft_b = checkout(client, auth_headers, case_id)
    payload_a = copy.deepcopy(draft_a['payload'])
    payload_b = copy.deepcopy(draft_b['payload'])
    payload_a['batch'] = '甲改批次名'
    payload_b['menu'][0]['servings'] = 140

    first = submit(client, auth_headers, case_id, make_token(), 1, payload_a)
    assert first.json()['result_version'] == 2
    second = submit(client, auth_headers, case_id, make_token(), 1, payload_b)
    # 互不冲突，第二份与先入库的 v2 合并成 v3。
    assert second.json()['status'] == 'accepted'
    assert second.json()['result_version'] == 3
    head = client.get(f'/cases/{case_id}/versions/3', headers=auth_headers).json()
    assert head['payload']['batch'] == '甲改批次名'
    assert head['payload']['menu'][0]['servings'] == 140


def test_delete_recipe_vs_new_reference_rejected(client, auth_headers, sample_case, make_token):
    case_id = sample_case['id']
    draft_a = checkout(client, auth_headers, case_id)
    draft_b = checkout(client, auth_headers, case_id)

    # 甲删除配方 R02，并同时移除它在投料明细中的两处引用，保证甲的交稿本身可入库。
    target = 'R02'
    payload_a = copy.deepcopy(draft_a['payload'])
    payload_a['recipes'] = [row for row in payload_a['recipes'] if row['recipe'] != target]
    payload_a['components'] = [row for row in payload_a['components']
                               if row['parent'] != target and row['component'] != target]

    # 乙在同一版基线上新增一条指向 R02 的投料关系。
    payload_b = copy.deepcopy(draft_b['payload'])
    payload_b['components'].append({'parent': 'C01', 'component': target, 'qty': 0.01})

    first = submit(client, auth_headers, case_id, make_token(), 1, payload_a)
    assert first.json()['status'] == 'accepted'
    second = submit(client, auth_headers, case_id, make_token(), 1, payload_b)
    assert second.json()['status'] == 'rejected'
    assert any(c.get('编号') == target for c in second.json()['conflicts'])


def test_run_snapshots_checked_in_version(client, auth_headers, sample_case, make_token):
    case_id = sample_case['id']
    # 排队时固化 v1。
    run_v1 = client.post(f'/cases/{case_id}/runs', headers=auth_headers).json()
    assert run_v1['archive_version_no'] == 1

    # 再交一版 v2。
    draft = checkout(client, auth_headers, case_id)
    edited = copy.deepcopy(draft['payload'])
    edited['batch'] = '排队后才入库的版本'
    submit(client, auth_headers, case_id, make_token(), 1, edited)

    # 已排队的执行单仍指向 v1，新单才用 v2。
    old_run = client.get('/runs', headers=auth_headers).json()
    queued = next(row for row in old_run if row['id'] == run_v1['id'])
    assert queued['archive_version_no'] == 1
    run_v2 = client.post(f'/cases/{case_id}/runs', headers=auth_headers).json()
    assert run_v2['archive_version_no'] == 2


def test_merged_payload_still_validated(client, auth_headers, sample_case, make_token):
    case_id = sample_case['id']
    draft = checkout(client, auth_headers, case_id)
    bad = copy.deepcopy(draft['payload'])
    bad['menu'][0]['servings'] = 0  # 非法份数
    resp = submit(client, auth_headers, case_id, make_token(), 1, bad)
    assert resp.json()['status'] == 'rejected'
    assert '校验' in resp.json()['conflicts'][0]['原因']

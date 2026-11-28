"""档案版本化、离线领稿与交稿合并。

规则要点（见 ARCHIVE.md）：

- 每个档案维护一串整版快照，版号从 1 递增；
- 领稿返回某一已入库整版，交稿以领稿版为基线做三方合并；
- 同一交稿令牌（client_token）重试不新增版本，成功仍返回首次入库版号，
  退回则返回首次的退回原因；
- 并发交稿在数据库事务内串行处理，后入库者必须核对先入库的改动；
- 只要有一处冲突，整份交稿退回，不产生新版本。
"""

from fastapi import HTTPException
from sqlalchemy import select

from src.config.settings import engine
from src.constants.workflow import SubmissionStatus
from src.models.tables import audit, cases, submissions, versions
from src.services import domain
from src.services.merge import merge_archives
from src.utils.encoding import canonical
from src.utils.time import utc_time


def _log(conn, actor, action, reference):
    conn.execute(audit.insert().values(actor=actor, action=action,
                                       reference=str(reference), created_at=utc_time()))


def _get_case(conn, case_id):
    row = conn.execute(select(cases).where(cases.c.id == case_id)).mappings().first()
    if row is None:
        raise HTTPException(404, '找不到该档案')
    return dict(row)


def create_first_version(conn, case_id, payload, author, message='建档初版'):
    """建档时写入第 1 版，并让 cases.payload 指向同一整版快照。"""
    conn.execute(versions.insert().values(case_id=case_id, version_no=1, payload=payload,
                                          author=author, message=message, created_at=utc_time()))
    conn.execute(cases.update().where(cases.c.id == case_id).values(payload=payload))
    return 1


def list_versions(case_id):
    with engine.connect() as conn:
        _get_case(conn, case_id)
        rows = conn.execute(select(versions).where(versions.c.case_id == case_id)
                            .order_by(versions.c.version_no.desc())).mappings().all()
        return [dict(row) for row in rows]


def get_version(case_id, version_no):
    with engine.connect() as conn:
        _get_case(conn, case_id)
        if version_no == 0:
            row = conn.execute(select(versions).where(versions.c.case_id == case_id)
                               .order_by(versions.c.version_no.desc()).limit(1)).mappings().first()
        else:
            row = conn.execute(select(versions).where(versions.c.case_id == case_id,
                               versions.c.version_no == version_no)).mappings().first()
        if row is None:
            raise HTTPException(404, '找不到该档案版本')
        return dict(row)


def checkout(case_id, actor, version_no=0):
    """领一份离线档案：固定基线版号，交稿时凭它做三方合并。"""
    with engine.begin() as conn:
        _get_case(conn, case_id)
        head = conn.execute(select(versions).where(versions.c.case_id == case_id)
                            .order_by(versions.c.version_no.desc()).limit(1)).mappings().first()
        if head is None:
            raise HTTPException(409, '档案尚未初始化版本')
        if version_no:
            base = conn.execute(select(versions).where(versions.c.case_id == case_id,
                                versions.c.version_no == version_no)).mappings().first()
            if base is None:
                raise HTTPException(404, '找不到该档案版本')
        else:
            base = head
        _log(conn, actor, 'checkout', f'{case_id}#v{base.version_no}')
        return {
            'case_id': case_id,
            'base_version': base.version_no,
            'head_version': head.version_no,
            'payload': base.payload,
            'checked_out_at': utc_time(),
        }


def list_submissions(case_id):
    with engine.connect() as conn:
        _get_case(conn, case_id)
        rows = conn.execute(select(submissions).where(submissions.c.case_id == case_id)
                            .order_by(submissions.c.id.desc())).mappings().all()
        return [dict(row) for row in rows]


def submit(case_id, client_token, base_version, payload, actor, message=''):
    token = (client_token or '').strip()
    if not token or len(token) > 64:
        raise HTTPException(422, '交稿令牌须为 1 至 64 个字符，用于失败重试的幂等识别。')
    if not isinstance(payload, dict):
        raise HTTPException(422, '交稿内容须为档案对象。')
    if len(canonical(payload)) > 512 * 1024:
        raise HTTPException(422, '业务输入超过 512 KiB。')

    with engine.begin() as conn:
        # 行锁串行化同一档案的并发交稿，后到者必须基于最新已入库版本核对。
        _get_case(conn, case_id)
        locked = conn.execute(select(cases.c.id).where(cases.c.id == case_id)
                              .with_for_update()).first()
        if locked is None:
            raise HTTPException(404, '找不到该档案')

        # 幂等：同一令牌直接回放首次结论，不再次合并、不新增版本。
        prior = conn.execute(select(submissions).where(
            submissions.c.case_id == case_id,
            submissions.c.client_token == token)).mappings().first()
        if prior is not None:
            return _submission_view(dict(prior), replayed=True)

        head = conn.execute(select(versions).where(versions.c.case_id == case_id)
                            .order_by(versions.c.version_no.desc()).limit(1)).mappings().first()
        if head is None:
            raise HTTPException(409, '档案尚未初始化版本')
        base = conn.execute(select(versions).where(versions.c.case_id == case_id,
                            versions.c.version_no == base_version)).mappings().first()
        if base is None:
            raise HTTPException(422, f'基线版本 v{base_version} 不存在，请重新领稿。')

        merged, conflicts = merge_archives(base.payload, payload, head.payload)
        now = utc_time()
        if conflicts:
            inserted = conn.execute(submissions.insert().values(
                case_id=case_id, client_token=token, base_version=base_version,
                head_version=head.version_no, payload=payload,
                status=SubmissionStatus.REJECTED, conflicts=conflicts,
                author=actor, created_at=now))
            sub_id = inserted.inserted_primary_key[0]
            _log(conn, actor, 'submit_rejected', sub_id)
            row = dict(conn.execute(select(submissions).where(submissions.c.id == sub_id))
                       .mappings().first())
            return _submission_view(row, conflicts=conflicts)

        # 入库前再跑一遍领域校验，拒绝结构不合法的档案（例如份数越界）。
        try:
            if callable(getattr(domain, 'validate', None)):
                domain.validate(merged)
        except (ValueError, TypeError) as exc:
            inserted = conn.execute(submissions.insert().values(
                case_id=case_id, client_token=token, base_version=base_version,
                head_version=head.version_no, payload=payload,
                status=SubmissionStatus.REJECTED,
                conflicts=[{'集合': '档案', '原因': f'合并结果未通过校验：{exc}'}],
                author=actor, created_at=now))
            sub_id = inserted.inserted_primary_key[0]
            _log(conn, actor, 'submit_rejected', sub_id)
            row = dict(conn.execute(select(submissions).where(submissions.c.id == sub_id))
                       .mappings().first())
            return _submission_view(row, conflicts=row['conflicts'])

        next_no = head.version_no + 1
        conn.execute(versions.insert().values(case_id=case_id, version_no=next_no, payload=merged,
                                               author=actor, message=message[:200], created_at=now))
        conn.execute(cases.update().where(cases.c.id == case_id).values(payload=merged))
        inserted = conn.execute(submissions.insert().values(
            case_id=case_id, client_token=token, base_version=base_version,
            head_version=head.version_no, payload=payload,
            status=SubmissionStatus.ACCEPTED, result_version=next_no,
            conflicts=None, author=actor, created_at=now))
        sub_id = inserted.inserted_primary_key[0]
        _log(conn, actor, 'submit_accepted', f'{case_id}#v{next_no}')
        row = dict(conn.execute(select(submissions).where(submissions.c.id == sub_id))
                   .mappings().first())
        return _submission_view(row)


def _submission_view(row, replayed=False, conflicts=None):
    return {
        'id': row['id'],
        'case_id': row['case_id'],
        'client_token': row['client_token'],
        'base_version': row['base_version'],
        'head_version': row['head_version'],
        'status': row['status'],
        'result_version': row['result_version'],
        'conflicts': conflicts if conflicts is not None else row['conflicts'],
        'replayed': replayed,
        'author': row['author'],
        'created_at': row['created_at'],
    }


def archive_overview(case_id):
    """档案页面：版本时间线 + 交稿记录（含退回原因）。"""
    with engine.connect() as conn:
        case = _get_case(conn, case_id)
        version_rows = conn.execute(select(
            versions.c.version_no, versions.c.author, versions.c.message,
            versions.c.created_at)
            .where(versions.c.case_id == case_id)
            .order_by(versions.c.version_no.desc())).mappings().all()
        submission_rows = conn.execute(select(submissions).where(
            submissions.c.case_id == case_id).order_by(submissions.c.id.desc())).mappings().all()
    return {
        'case': case,
        'versions': [dict(row) for row in version_rows],
        'submissions': [dict(row) for row in submission_rows],
    }

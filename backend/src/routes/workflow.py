from fastapi import APIRouter, Depends
from sqlalchemy import text

from src.config.settings import cache, engine
from src.controllers.workflow import download
from src.models.tables import audit, cases, evidence, runs
from src.schemas.workflow import (CaseForm, CheckoutForm, LoginForm, ReviewForm,
                                  SubmitForm)
from src.services import domain, workflow
from src.services import archives
from src.services.security import current_user, login, operator, reviewer

router = APIRouter()


@router.get('/health')
def health():
    with engine.connect() as conn:
        conn.execute(text('SELECT 1')).scalar_one()
    cache.ping()
    return {'ok': True}


@router.post('/login')
def sign_in(form: LoginForm):
    return login(form.username, form.password)


@router.get('/spec')
def spec(_=Depends(current_user)):
    return domain.SPEC


@router.get('/cases')
def list_cases(_=Depends(current_user)):
    return workflow.recent(cases)


@router.post('/cases', status_code=201)
def create_case(form: CaseForm, actor=Depends(operator)):
    return workflow.make_case(form.title, form.payload, actor)


@router.get('/cases/{case_id}/archive')
def case_archive(case_id: int, _=Depends(current_user)):
    """档案页面：版本时间线与每份交稿的入库/退回原因。"""
    return archives.archive_overview(case_id)


@router.post('/cases/{case_id}/checkout')
def checkout_case(case_id: int, form: CheckoutForm, actor=Depends(operator)):
    """领取一份离线档案，固定基线版号（0 或不传表示最新版）。"""
    return archives.checkout(case_id, actor, form.version)


@router.post('/cases/{case_id}/submissions')
def submit_case(case_id: int, form: SubmitForm, actor=Depends(operator)):
    """离线交稿：三方合并，冲突整份退回；同令牌重试幂等。"""
    return archives.submit(case_id, form.client_token, form.base_version,
                           form.payload, actor, form.message)


@router.get('/cases/{case_id}/submissions')
def list_case_submissions(case_id: int, _=Depends(current_user)):
    return archives.list_submissions(case_id)


@router.get('/cases/{case_id}/versions')
def list_case_versions(case_id: int, _=Depends(current_user)):
    return archives.list_versions(case_id)


@router.get('/cases/{case_id}/versions/{version_no}')
def case_version(case_id: int, version_no: int, _=Depends(current_user)):
    return archives.get_version(case_id, version_no)


@router.get('/runs')
def list_runs(_=Depends(current_user)):
    return workflow.recent(runs)


@router.post('/cases/{case_id}/runs', status_code=202)
def start_run(case_id: int, actor=Depends(operator)):
    return workflow.enqueue(case_id, actor)


@router.get('/evidence')
def list_evidence(_=Depends(current_user)):
    return workflow.recent(evidence)


@router.get('/evidence/{identity}/download')
def export_evidence(identity: int, _=Depends(current_user)):
    return download(identity)


@router.post('/evidence/{identity}/review')
def review_evidence(identity: int, form: ReviewForm, actor=Depends(reviewer)):
    return workflow.review(identity, form.note, actor)


@router.get('/audit')
def list_audit(_=Depends(current_user)):
    return workflow.recent(audit)

from sqlalchemy import (JSON, Column, ForeignKey, Integer, MetaData, String,
                        Table, Text, UniqueConstraint)

schema = MetaData()
users = Table('accounts', schema,
    Column('id', Integer, primary_key=True),
    Column('username', String(40), nullable=False, unique=True),
    Column('password_hash', String(200), nullable=False),
    Column('role', String(20), nullable=False))
cases = Table('business_cases', schema,
    Column('id', Integer, primary_key=True),
    Column('slug', String(64), nullable=False, unique=True),
    Column('title', String(120), nullable=False),
    Column('payload', JSON, nullable=False),
    Column('author', String(40), nullable=False),
    Column('created_at', String(32), nullable=False))
# 档案版本：每次成功交稿生成一个整版快照，版号在单个档案内从 1 递增。
versions = Table('archive_versions', schema,
    Column('id', Integer, primary_key=True),
    Column('case_id', ForeignKey('business_cases.id'), nullable=False, index=True),
    Column('version_no', Integer, nullable=False),
    Column('payload', JSON, nullable=False),
    Column('author', String(40), nullable=False),
    Column('message', String(200)),
    Column('created_at', String(32), nullable=False),
    UniqueConstraint('case_id', 'version_no', name='uq_archive_version_no'))
# 交稿单：记录每次离线交稿，成功或退回都可在档案页面追溯。
submissions = Table('archive_submissions', schema,
    Column('id', Integer, primary_key=True),
    Column('case_id', ForeignKey('business_cases.id'), nullable=False, index=True),
    Column('client_token', String(64), nullable=False),
    Column('base_version', Integer, nullable=False),
    Column('head_version', Integer, nullable=False),
    Column('payload', JSON, nullable=False),
    Column('status', String(16), nullable=False, index=True),
    Column('result_version', Integer),
    Column('conflicts', JSON),
    Column('author', String(40), nullable=False),
    Column('created_at', String(32), nullable=False),
    UniqueConstraint('case_id', 'client_token', name='uq_submission_token'))
runs = Table('business_runs', schema,
    Column('id', Integer, primary_key=True),
    Column('case_id', ForeignKey('business_cases.id'), nullable=False, index=True),
    Column('status', String(20), nullable=False, index=True),
    Column('owner', String(40), nullable=False),
    Column('attempt_token', String(36)),
    # 展算只使用排队那一刻已入库的整版档案快照。
    Column('archive_version_id', ForeignKey('archive_versions.id')),
    Column('archive_version_no', Integer),
    Column('started_at', String(32)),
    Column('finished_at', String(32)),
    Column('created_at', String(32), nullable=False),
    Column('error', Text))
evidence = Table('business_evidence', schema,
    Column('id', Integer, primary_key=True),
    Column('run_id', ForeignKey('business_runs.id'), nullable=False, unique=True),
    Column('report', JSON, nullable=False),
    Column('digest', String(64), nullable=False),
    Column('reviewer', String(40)),
    Column('review_note', String(500)),
    Column('reviewed_at', String(32)))
audit = Table('audit_events', schema,
    Column('id', Integer, primary_key=True),
    Column('actor', String(40), nullable=False),
    Column('action', String(32), nullable=False),
    Column('reference', String(50), nullable=False),
    Column('created_at', String(32), nullable=False))

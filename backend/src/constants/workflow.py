from enum import StrEnum


class Role(StrEnum):
    OPERATOR = 'operator'
    REVIEWER = 'reviewer'
    VIEWER = 'viewer'


class Status(StrEnum):
    QUEUED = 'queued'
    RUNNING = 'running'
    COMPLETE = 'complete'
    FAILED = 'failed'


class SubmissionStatus(StrEnum):
    ACCEPTED = 'accepted'   # 成功入库，生成新版号
    REJECTED = 'rejected'   # 存在冲突，整份退回（不产生新版本）

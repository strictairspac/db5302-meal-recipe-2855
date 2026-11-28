"""轻量幂等迁移：为版本化上线前的旧库补齐 archive 相关结构。

全新数据库直接由 MetaData.create_all 建出全部表；这里只处理「旧库已存在
business_runs，但缺少版本快照列」的升级场景，按信息架构判断后补列，可重复执行。
"""

from sqlalchemy import inspect, text

from src.models.tables import runs

REQUIRED_RUN_COLUMNS = {
    'archive_version_id': 'INTEGER NULL',
    'archive_version_no': 'INTEGER NULL',
}


def ensure_archive_schema(engine):
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    if runs.name not in existing_tables:
        return  # 全新库，交给 create_all 统一创建。
    present = {column['name'] for column in inspector.get_columns(runs.name)}
    with engine.begin() as conn:
        for name, ddl in REQUIRED_RUN_COLUMNS.items():
            if name not in present:
                conn.execute(text(f'ALTER TABLE {runs.name} ADD COLUMN {name} {ddl}'))

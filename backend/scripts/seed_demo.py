from sqlalchemy import func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.postgresql import insert as postgres_insert

from src.config.settings import IS_MYSQL, engine
from src.constants.workflow import Role
from src.models.tables import audit, cases, evidence, runs, schema, users, versions
from src.services.domain import SPEC
from src.services.security import hash_password
from src.utils.time import utc_time


def keep_existing(conn, table, key, values):
    if IS_MYSQL:
        statement = mysql_insert(table).values(**values).on_duplicate_key_update(id=table.c.id)
    else:
        statement = postgres_insert(table).values(**values).on_conflict_do_nothing(index_elements=[key])
    conn.execute(statement)


def seed():
    with engine.begin() as conn:
        for role in Role:
            keep_existing(conn, users, 'username', {'username': role.value, 'role': role.value,
                'password_hash': hash_password('Demo-Walkthrough-2026')})
        keep_existing(conn, cases, 'slug', {'slug': 'demo', 'title': SPEC['name'],
            'payload': SPEC['sample'], 'author': 'demo', 'created_at': utc_time()})
        demo_case = conn.execute(select(cases).where(cases.c.slug == 'demo')).mappings().one()
        # 老演示库可能还没有任何版本，补建档初版，保证领稿/展算都有整版可用。
        has_version = conn.execute(select(func.count()).select_from(versions)
                                   .where(versions.c.case_id == demo_case.id)).scalar_one()
        if not has_version:
            conn.execute(versions.insert().values(case_id=demo_case.id, version_no=1,
                payload=demo_case.payload, author='demo', message='建档初版',
                created_at=utc_time()))
        return {table.name: conn.execute(select(func.count()).select_from(table)).scalar_one()
                for table in (users, cases, runs, evidence, audit, versions)}


if __name__ == '__main__':
    schema.create_all(engine)
    print(seed())

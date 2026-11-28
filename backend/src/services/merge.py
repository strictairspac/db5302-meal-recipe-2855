"""离线档案的三方合并。

两位计划员可以从同一版档案各领一份离线修改。交回时以领稿时的基线版本
（base）、交稿（mine）和当前最新已入库版本（theirs/head）做三方合并：

- 互不冲突的修改自动合并；
- 同一条记录的同一栏被两边改成不同值，整份交稿退回；
- 一边删除配方、另一边新增对它的引用，整份交稿退回；
- 合并后出现指向不存在编号的引用，同样退回。

合并逻辑是纯函数，不依赖数据库，便于单测覆盖全部退回场景。
"""

from src.utils.encoding import canonical

# 记录集合 -> 该集合中每条记录的主键栏位（components 用复合主键）。
COLLECTIONS = {
    'menu': 'line',
    'recipes': 'recipe',
    'ingredients': 'ingredient',
    'components': ('parent', 'component'),
}
# (来源集合, 引用栏位, 可指向的目标集合)
REFERENCE_TARGETS = [
    ('menu', 'recipe', ('recipes',)),
    ('components', 'parent', ('recipes',)),
    ('components', 'component', ('recipes', 'ingredients')),
]


def _record_key(kind, row):
    key_field = COLLECTIONS[kind]
    if isinstance(key_field, tuple):
        return tuple(row.get(field) for field in key_field)
    return row.get(key_field)


def _index(kind, rows):
    return {_record_key(kind, row): row for row in rows}


def _collection(payload, kind):
    rows = payload.get(kind)
    return list(rows) if isinstance(rows, list) else []


def _same_value(left, right):
    return canonical(left) == canonical(right)


def _label(key):
    return key if not isinstance(key, tuple) else '/'.join(str(part) for part in key)


def _conflict(kind, reason, **detail):
    item = {'集合': kind, '原因': reason}
    item.update(detail)
    return item


def merge_archives(base, mine, theirs):
    """返回 (merged_payload, conflicts)。conflicts 为空表示可以入库。"""
    conflicts = []
    merged = {}

    # 顶层标量（如批次名）按同一套字段级三方规则合并。
    top_keys = set(base) | set(mine) | set(theirs)
    for key in top_keys:
        if key in COLLECTIONS:
            continue
        base_v, mine_v, theirs_v = base.get(key), mine.get(key), theirs.get(key)
        if _same_value(mine_v, theirs_v):
            merged[key] = mine_v
        elif _same_value(base_v, mine_v):
            merged[key] = theirs_v
        elif _same_value(base_v, theirs_v):
            merged[key] = mine_v
        else:
            conflicts.append(_conflict('档案', '同一栏位被两边改成不同值',
                                       栏位=key, 交稿值=mine_v, 已入库值=theirs_v))

    for kind in COLLECTIONS:
        base_rows = _index(kind, _collection(base, kind))
        mine_rows = _index(kind, _collection(mine, kind))
        theirs_rows = _index(kind, _collection(theirs, kind))
        out_rows = []
        # 保留各侧首次出现的顺序（基线在前，新增在后），避免合并后重排记录。
        ordered_keys = list(base_rows)
        for key in list(mine_rows) + list(theirs_rows):
            if key not in base_rows and key not in ordered_keys:
                ordered_keys.append(key)
        all_keys = set(base_rows) | set(mine_rows) | set(theirs_rows)
        for key in ordered_keys:
            if key not in all_keys:
                continue
            b, m, t = base_rows.get(key), mine_rows.get(key), theirs_rows.get(key)
            label = _label(key)

            if b is None:  # 基线没有：新增记录。
                if m is not None and t is not None:
                    if _same_value(m, t):
                        out_rows.append(m)
                    else:
                        conflicts.append(_conflict(kind, '两边新增了同一编号但内容不同',
                                                   记录=label, 交稿=m, 已入库=t))
                        out_rows.append(m)
                elif m is not None:
                    out_rows.append(m)
                else:
                    out_rows.append(t)
                continue

            if m is None and t is None:  # 两边都删除：删除生效。
                continue
            if m is None:  # 交稿删除，他侧保留。
                if _same_value(b, t):
                    continue  # 他侧没改，删除生效。
                conflicts.append(_conflict(kind, '交稿删除了记录，另一边仍在修改', 记录=label))
                out_rows.append(t)
                continue
            if t is None:  # 他侧删除，交稿保留。
                if _same_value(b, m):
                    continue  # 交稿没改，删除生效。
                conflicts.append(_conflict(kind, '记录已被另一边删除，交稿仍在修改', 记录=label))
                out_rows.append(m)
                continue

            # 两边都保留：逐栏位三方合并。
            row = {}
            for field in set(b) | set(m) | set(t):
                bv, mv, tv = b.get(field), m.get(field), t.get(field)
                if _same_value(mv, tv):
                    row[field] = mv
                elif _same_value(bv, mv):
                    row[field] = tv
                elif _same_value(bv, tv):
                    row[field] = mv
                else:
                    conflicts.append(_conflict(kind, '同一栏位被两边改成不同值',
                                               记录=label, 栏位=field,
                                               交稿值=mv, 已入库值=tv))
                    row[field] = mv
            out_rows.append(row)

        merged[kind] = out_rows

    _reference_conflicts(merged, conflicts)
    return merged, conflicts


def _reference_conflicts(merged, conflicts):
    existing = {}
    for kind in ('recipes', 'ingredients'):
        field = COLLECTIONS[kind]
        for row in merged.get(kind, []):
            existing.setdefault(row[field], set()).add(kind)

    for source, field, allowed_targets in REFERENCE_TARGETS:
        for row in merged.get(source, []):
            code = row.get(field)
            if code is None:
                continue
            target_kinds = existing.get(code)
            label = _label(_record_key(source, row))
            if not target_kinds:
                conflicts.append(_conflict(source, '引用的编号在合并后不存在',
                                           记录=label, 栏位=field, 编号=code))
            elif not (target_kinds & set(allowed_targets)):
                conflicts.append(_conflict(source, '引用指向了错误类型的记录（此处只能引用配方）',
                                           记录=label, 栏位=field, 编号=code))

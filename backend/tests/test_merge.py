"""合并引擎纯函数测试（无需数据库）。"""

from src.services.merge import merge_archives


def base_payload():
    return {
        'batch': '周一午餐',
        'recipes': [
            {'recipe': 'R01', 'name': '葱油汁', 'unit': 'kg'},
            {'recipe': 'C01', 'name': '拌面', 'unit': '份'},
        ],
        'ingredients': [
            {'ingredient': 'M01', 'name': '大豆油', 'unit': 'kg', 'stock': 1, 'pack': 2},
        ],
        'menu': [
            {'line': 'L01', 'recipe': 'C01', 'servings': 100},
        ],
        'components': [
            {'parent': 'C01', 'component': 'R01', 'qty': 0.02},
            {'parent': 'R01', 'component': 'M01', 'qty': 0.5},
        ],
    }


def test_disjoint_changes_merge_cleanly():
    base = base_payload()
    mine = base_payload()
    theirs = base_payload()
    mine['recipes'][0]['name'] = '葱油汁（改）'        # 计划员甲改名称
    theirs['menu'][0]['servings'] = 120              # 计划员乙改份数

    merged, conflicts = merge_archives(base, mine, theirs)
    assert conflicts == []
    assert merged['recipes'][0]['name'] == '葱油汁（改）'
    assert merged['menu'][0]['servings'] == 120


def test_same_field_different_values_rejects():
    base = base_payload()
    mine = base_payload()
    theirs = base_payload()
    mine['ingredients'][0]['stock'] = 2
    theirs['ingredients'][0]['stock'] = 3

    _, conflicts = merge_archives(base, mine, theirs)
    assert any(c['原因'] == '同一栏位被两边改成不同值' and c['栏位'] == 'stock'
               for c in conflicts)


def test_same_field_same_value_is_not_conflict():
    base = base_payload()
    mine = base_payload()
    theirs = base_payload()
    mine['ingredients'][0]['stock'] = 2
    theirs['ingredients'][0]['stock'] = 2

    merged, conflicts = merge_archives(base, mine, theirs)
    assert conflicts == []
    assert merged['ingredients'][0]['stock'] == 2


def test_delete_recipe_while_other_adds_reference_rejects():
    base = base_payload()
    mine = base_payload()
    theirs = base_payload()
    # 甲删除配方 R01。
    mine['recipes'] = [row for row in mine['recipes'] if row['recipe'] != 'R01']
    # 乙新增一条指向 R01 的投料关系。
    theirs['components'].append({'parent': 'C01', 'component': 'R01', 'qty': 0.09})

    _, conflicts = merge_archives(base, mine, theirs)
    reasons = {(c['原因'], c.get('编号')) for c in conflicts}
    assert any('引用的编号在合并后不存在' == reason and code == 'R01'
               for reason, code in reasons)


def test_delete_recipe_while_other_edits_it_rejects():
    base = base_payload()
    mine = base_payload()
    theirs = base_payload()
    mine['recipes'] = [row for row in mine['recipes'] if row['recipe'] != 'R01']
    theirs['recipes'][0]['name'] = '改名葱油汁'

    _, conflicts = merge_archives(base, mine, theirs)
    assert any(c['原因'] == '交稿删除了记录，另一边仍在修改' for c in conflicts)


def test_both_delete_same_record_is_clean():
    base = base_payload()
    mine = base_payload()
    theirs = base_payload()
    mine['components'] = []
    theirs['components'] = []

    merged, conflicts = merge_archives(base, mine, theirs)
    assert conflicts == []
    assert merged['components'] == []


def test_dangling_reference_after_merge_rejects():
    base = base_payload()
    mine = base_payload()
    mine['components'].append({'parent': 'C01', 'component': 'M99', 'qty': 1})

    merged, conflicts = merge_archives(base, mine, base)
    assert any(c['原因'] == '引用的编号在合并后不存在' and c.get('编号') == 'M99'
               for c in conflicts)


def test_parent_cannot_point_to_ingredient():
    base = base_payload()
    mine = base_payload()
    mine['components'].append({'parent': 'M01', 'component': 'C01', 'qty': 1})

    _, conflicts = merge_archives(base, mine, base)
    assert any('只能引用配方' in c['原因'] for c in conflicts)


def test_top_level_scalar_conflict():
    base = base_payload()
    mine = base_payload()
    theirs = base_payload()
    mine['batch'] = '周一午餐（甲）'
    theirs['batch'] = '周一午餐（乙）'

    _, conflicts = merge_archives(base, mine, theirs)
    assert any(c['集合'] == '档案' and c['栏位'] == 'batch' for c in conflicts)


def test_additions_on_both_sides_kept():
    base = base_payload()
    mine = base_payload()
    theirs = base_payload()
    mine['ingredients'].append({'ingredient': 'M02', 'name': '香葱', 'unit': 'kg',
                                'stock': 0.5, 'pack': 0.5})
    theirs['ingredients'].append({'ingredient': 'M03', 'name': '食盐', 'unit': 'kg',
                                  'stock': 0.2, 'pack': 1})

    merged, conflicts = merge_archives(base, mine, theirs)
    assert conflicts == []
    codes = {row['ingredient'] for row in merged['ingredients']}
    assert {'M01', 'M02', 'M03'} <= codes

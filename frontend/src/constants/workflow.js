export const roleLabels = {operator:'经办员', reviewer:'复核员', viewer:'观察员'};
export const statusLabels = {queued:'排队中', running:'执行中', complete:'已完成', failed:'执行失败'};
export const submissionLabels = {accepted:'已入库', rejected:'已退回'};
export const conflictReasonHints = {
  '同一栏位被两边改成不同值':'同一条记录的同一栏被两边填了不同值',
  '记录已被另一边删除，交稿仍在修改':'另一边已删除该记录',
  '交稿删除了记录，另一边仍在修改':'本稿删除了记录，但另一边仍在修改',
  '引用的编号在合并后不存在':'引用的编号已被删除或不存在',
  '两边新增了同一编号但内容不同':'两边新增了同编号但内容不一致',
  '引用指向了错误类型的记录（此处只能引用配方）':'引用类型不正确',
};

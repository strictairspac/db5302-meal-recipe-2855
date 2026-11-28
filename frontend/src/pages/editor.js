import {heading} from '../components/common/heading.js';
import {fields, readFields} from '../components/fields.js';
import {topic} from '../constants/project.js';
import {submissionLabels, conflictReasonHints} from '../constants/workflow.js';
import {esc} from '../utils/dom.js';
import {submit} from '../hooks/submit.js';
import {go} from '../router/hash.js';

function makeToken() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID();
  return `t-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function editorPage(state, identity, query = {}) {
  if (state.session.role !== 'operator') {
    return heading(topic.modules[1], '经办员可以建立并提交业务档案。');
  }
  const original = state.cases.find(row => row.id === identity);
  // 离线改稿模式：基于某个已入库版本领稿；否则是建档（用演示样例）。
  const offline = Boolean(original);
  const baseVersion = offline ? Number(query.base) || 0 : 0;
  const payload = offline
    ? (state.checkout?.payload || original.payload)
    : state.spec.sample;
  state.draft = payload;
  state.editorContext = {
    offline, caseId: original?.id || 0,
    baseVersion: offline ? (state.checkout?.base_version || baseVersion) : 0,
    token: makeToken(),
  };
  const title = offline
    ? `离线改稿 · ${original.title}（基线 v${state.editorContext.baseVersion}）`
    : '建立档案';
  return `${heading(title, offline
    ? '领稿后可离线修改。交回时与最新已入库版本三方合并：互不冲突的改动自动入库，任一冲突整份退回，可在档案页查看退回原因。'
    : state.spec.guidance)}
    <form id="case-form">
      ${offline ? `<p class="note">交稿令牌（失败重试时保持不变，成功重试不新增版本）：<code>${esc(state.editorContext.token)}</code></p>` : ''}
      <label class="field title-field"><span>档案名称</span><input name="title" required maxlength="120" value="${esc((original?.title || state.spec.name) + (offline ? ' · 离线交稿' : ' · 复核'))}" /></label>
      ${offline ? '<label class="field"><span>本次改动说明（可选）</span><input name="message" maxlength="200" placeholder="例如：调整小麦粉库存" /></label>' : ''}
      <div class="field-grid">${fields(payload, state.spec.field_labels)}</div>
      <div class="actions form-actions">
        <button>${offline ? '交回合并' : '保存并提交执行'}</button>
        <a class="secondary" href="${offline ? `#archive/${original.id}` : '#cases'}">返回</a>
      </div>
    </form>`;
}

function conflictRows(conflicts) {
  return (conflicts || []).map(item => `<li>
    <strong>${esc(conflictReasonHints[item['原因']] || item['原因'] || '冲突')}</strong>
    ${item['记录'] ? `（记录 ${esc(String(item['记录']))}${item['栏位'] ? ` / 栏位 ${esc(String(item['栏位']))}` : ''}）` : ''}
    ${item['编号'] != null ? `涉及编号 ${esc(String(item['编号']))}` : ''}
  </li>`).join('');
}

export function bindEditor(state, api, fail, refresh) {
  submit('case-form', async data => {
    const payload = readFields(state.draft, state.spec.field_labels);
    const ctx = state.editorContext || {};
    if (!ctx.offline) {
      // 建档路径：创建档案并排队展算（保持原有行为）。
      const draft = await api('/cases', {method: 'POST', data: {title: data.get('title'), payload}});
      try {
        const run = await api(`/cases/${draft.id}/runs`, {method: 'POST'});
        go(`runs/${run.id}`);
      } catch (error) {
        go(`cases/${draft.id}`);
        fail(new Error(`档案已保存。提交执行失败：${error.message}`));
      }
      return;
    }
    // 离线交稿：带幂等令牌与基线版号。
    const body = {
      client_token: ctx.token,
      base_version: ctx.baseVersion,
      payload,
      message: data.get('message') || '',
    };
    const result = await api(`/cases/${ctx.caseId}/submissions`, {method: 'POST', data: body});
    if (result.status === 'accepted') {
      go(`archive/${ctx.caseId}`);
      return;
    }
    // 退回：保留当前编辑内容，展示原因，允许修正后用同一令牌重新交稿。
    const holder = document.getElementById('message');
    if (holder) {
      holder.className = 'error';
      holder.innerHTML = `整份交稿已退回（未生成新版本）。原因：<ul>${conflictRows(result.conflicts)}</ul>`;
    }
    state.lastRejection = result;
  }, fail);
}

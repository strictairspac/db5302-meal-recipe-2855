import {heading, panel} from '../components/common/heading.js';
import {records} from '../components/common/records.js';
import {submissionLabels, conflictReasonHints} from '../constants/workflow.js';
import {topic} from '../constants/project.js';
import {date, esc} from '../utils/dom.js';

function conflictList(conflicts) {
  if (!Array.isArray(conflicts) || !conflicts.length) return '';
  const rows = conflicts.map(item => [
    esc(item['集合'] || ''),
    esc(item['记录'] || ''),
    esc(item['栏位'] || ''),
    esc(conflictReasonHints[item['原因']] || item['原因'] || ''),
    esc(item['编号'] != null ? String(item['编号']) : ''),
  ]);
  return records(['集合', '记录', '栏位', '退回原因', '涉及编号'], rows);
}

export function archivePage(state, identity) {
  const overview = state.archive;
  const isOperator = state.session.role === 'operator';
  if (!overview) {
    return heading(topic.modules[0], '正在载入档案版本…');
  }
  const {case: caseRow, versions, submissions} = overview;
  const versionRows = versions.map(row => [
    `v${esc(row.version_no)}`,
    esc(row.author),
    esc(row.message || '—'),
    esc(date(row.created_at)),
    isOperator
      ? `<a href="#editor/${caseRow.id}?base=${row.version_no}">领此版离线改</a>`
      : `<a href="#cases/${caseRow.id}">查看档案</a>`,
  ]);
  const submissionRows = submissions.map(row => [
    esc(row.client_token.slice(0, 12)),
    `v${esc(row.base_version)} → v${esc(row.head_version)}`,
    `<span class="status" data-state="${esc(row.status)}">${esc(submissionLabels[row.status] || row.status)}</span>`,
    row.result_version ? `v${esc(row.result_version)}` : '—',
    esc(row.author),
    esc(date(row.created_at)),
  ]);
  const detail = submissions.map(row => `
    <article class="submission" data-status="${esc(row.status)}">
      <h3>交稿 ${esc(row.client_token.slice(0, 12))}
        <span class="status" data-state="${esc(row.status)}">${esc(submissionLabels[row.status] || row.status)}</span>
        ${row.replayed ? '<small>（重试回放，未重复处理）</small>' : ''}
      </h3>
      <p class="note">基线 v${esc(row.base_version)}，交回时最新已入库 v${esc(row.head_version)}${row.result_version ? `，入库为 v${esc(row.result_version)}` : '，未生成新版本'}。</p>
      ${row.status === 'rejected' ? panel('退回原因（整份退回，未改动已入库档案）', conflictList(row.conflicts)) : ''}
    </article>`).join('');

  return `${heading(`档案版本 · ${caseRow.title}`, '两位计划员可从同一版各领一份离线修改，交回时自动合并互不冲突的改动；任一处冲突则整份退回。',
    isOperator ? `<a class="button" href="#editor/${caseRow.id}?base=0">领最新版离线改</a>` : '')}
    <div class="spread">
      <section>${panel('已入库版本（整版快照）', records(['版号', '经办', '说明', '入库时间', '操作'], versionRows, '还没有版本。'))}</section>
      <aside class="brief">
        <h2>交稿规则</h2>
        <p class="note">同一栏被改成不同值、或一边删配方另一边新增对它的引用，都会整份退回。成功交稿重试不新增版本，仍返回首次入库版号。</p>
      </aside>
    </div>
    ${panel('交稿记录', records(['令牌', '基线→最新', '结果', '入库版号', '经办', '时间'], submissionRows, '还没有交稿记录。'))}
    ${detail ? `<div class="inspection">${detail}</div>` : ''}`;
}

export function bindArchive(state, api, fail, refresh) {
  // 领稿与交稿入口均为普通链接，由编辑器页负责领稿与提交。
}

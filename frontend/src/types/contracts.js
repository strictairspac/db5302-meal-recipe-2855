/** @typedef {{id:number, title:string, payload:object, author:string}} BusinessCase */
/** @typedef {{id:number, case_id:number, status:'queued'|'running'|'complete'|'failed', archive_version_no:?number}} Run */
/** @typedef {{id:number, run_id:number, digest:string, report:{summary:string, metrics:object, sections:Array}}} Evidence */
/**
 * @typedef {Object} ArchiveVersion
 * @property {number} id
 * @property {number} case_id
 * @property {number} version_no
 * @property {object} payload
 * @property {string} author
 * @property {?string} message
 * @property {string} created_at
 */
/**
 * @typedef {Object} ArchiveConflict
 * @property {string} 集合
 * @property {string} 原因
 * @property {string} [记录]
 * @property {string} [栏位]
 * @property {string} [编号]
 */
/**
 * @typedef {Object} Submission
 * @property {number} id
 * @property {number} case_id
 * @property {string} client_token
 * @property {number} base_version
 * @property {number} head_version
 * @property {'accepted'|'rejected'} status
 * @property {?number} result_version
 * @property {?ArchiveConflict[]} conflicts
 * @property {boolean} replayed
 * @property {string} author
 * @property {string} created_at
 */
/**
 * @typedef {Object} Checkout
 * @property {number} case_id
 * @property {number} base_version
 * @property {number} head_version
 * @property {object} payload
 * @property {string} checked_out_at
 */

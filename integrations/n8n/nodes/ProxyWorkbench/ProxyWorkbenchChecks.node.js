'use strict';

const { createHash } = require('node:crypto');
const { ProxyWorkbench } = require('./ProxyWorkbench.node.js');

const CREDENTIAL = 'proxyWorkbenchJobsApi';
const STATES = new Set(['created', 'queued', 'running', 'paused', 'succeeded', 'partial', 'failed', 'cancelled', 'timed_out']);
const REASONS = new Set(['cli_batch_journal', 'paused', 'not_running', 'collecting', 'awaiting_checkpoint',
	'insufficient_samples', 'no_goal', 'target_unreachable', 'no_matches']);
const JOB = /^job-[a-f0-9]{16}$/;
const ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;
const count = n => Number.isSafeInteger(n) && n >= 0;
const matches = (v, pattern) => typeof v === 'string' && pattern.test(v);

class CheckError extends Error {}

async function savedScope(context) {
	let value;
	try {
		value = await context.getCredentials(CREDENTIAL, 0);
	} catch {
		throw new CheckError('access_denied');
	}
	if (!value || !matches(value.apiKey, /^[!-~]{1,4096}$/)) throw new CheckError('access_denied');
	if (!matches(value.collectionId, ID) || !matches(value.profileId, ID) || value.profileId === 'unprofiled'
			|| !count(value.profileRevision) || !value.profileRevision) throw new CheckError('invalid_scope');
	return value;
}

function progress(value, jobId, scope) {
	const { id, kind, state, phase, progress, eta } = value;
	if (value.collection_id !== scope.collectionId || value.profile_id !== scope.profileId ||
			value.profile_revision !== scope.profileRevision) throw new CheckError('invalid_scope');
	if (id !== jobId || kind !== 'run' || !STATES.has(state) || !['collect', 'check'].includes(phase) ||
			!progress || ![progress.total, progress.finished, progress.unfinished].every(count) ||
			progress.total !== progress.finished + progress.unfinished || eta?.state !== state) {
		throw new CheckError('invalid_response');
	}
	const forecast = {};
	for (const field of ['checked', 'pending', 'new_checks', 'reused_checks', 'requested', 'found', 'remaining']) {
		if (eta[field] !== null && !count(eta[field])) throw new CheckError('invalid_response');
		forecast[field] = eta[field];
	}
	if ((eta.new_checks === null) !== (eta.reused_checks === null) ||
			(eta.new_checks !== null && eta.checked !== eta.new_checks + eta.reused_checks) ||
			(eta.remaining !== null && (eta.requested === null || eta.found === null ||
				eta.remaining !== Math.max(0, eta.requested - eta.found)))) throw new CheckError('invalid_response');
	for (const name of ['eta_goal', 'eta_queue']) {
		const seconds = eta[name + '_s'], reason = eta[name + '_reason'];
		if (seconds === null ? !REASONS.has(reason) :
			(!Number.isFinite(seconds) || seconds < 0 || seconds > Number.MAX_SAFE_INTEGER || reason !== null)) {
			throw new CheckError('invalid_response');
		}
		forecast[name + '_s'] = seconds;
		forecast[name + '_reason'] = reason;
	}
	return { job_id: id, state, phase, total: progress.total, finished: progress.finished,
		unfinished: progress.unfinished, eta: forecast };
}

async function submit(context) {
	const get = name => context.getNodeParameter(name, 0);
	if (get('allowRun') !== true) throw new CheckError('start_disabled');
	const items = get('maxItems'), seconds = get('maxSeconds'), want = get('want');
	if (![items, seconds, want].every(count) || items < 1 || items > 100 || seconds < 1 ||
			seconds > 120 || want < 1 || want > items) throw new CheckError('invalid_limits');
	const requestId = get('requestId');
	if (!matches(requestId, ID)) throw new CheckError('invalid_request_id');
	const scope = await savedScope(context);
	const { collectionId, profileId, profileRevision } = scope;
	const jobs = await ProxyWorkbench.jobRequest(scope, '/v1/jobs?compact=true&limit=1');
	if (!count(jobs.total) || !Array.isArray(jobs.items) || jobs.items.length !== Math.min(jobs.total, 1)) {
		throw new CheckError('invalid_response');
	}
	const collection = await ProxyWorkbench.jobRequest(scope, '/v1/collections/' + collectionId);
	if (collection.id !== collectionId || collection.kind !== 'private' || collection.archived_at !== null) {
		throw new CheckError('invalid_scope');
	}
	// Keep the same key if limits change. The API must reject a changed body under a used key.
	const workflow = context.getWorkflow().id;
	const node = context.getNode();
	if (!workflow || !(node.id || node.name)) throw new CheckError('invalid_request_id');
	const identity = ['n8n-workbench-v1', workflow, node.id || node.name, requestId];
	const requestKey = createHash('sha256').update(JSON.stringify(identity)).digest('hex');
	const body = {
		collection_id: collectionId, profile_id: profileId, profile_revision: profileRevision,
		no_sources: true, reuse_fresh: false, max_seconds: seconds, workers: 2, rate: 2, max_per_host: 1,
		want, cancel_on_goal: true, budget: { max_items: items, max_requests: Math.min(100, 4 * items), max_bytes: 4194304 },
	};
	const job = await ProxyWorkbench.jobRequest(scope, '/v1/checks/run', body, requestKey);
	if (job.no_sources !== true) throw new CheckError('incompatible_api');
	if (job.kind !== 'run' || job.collection_id !== collectionId || !matches(job.job_id, JOB) || !STATES.has(job.state)) {
		throw new CheckError('invalid_response');
	}
	return { job_id: job.job_id, state: job.state };
}

const start = { show: { operation: ['start'] } };
class ProxyWorkbenchChecks {
	constructor() {
		this.description = {
			displayName: 'Proxy Workbench Checks', name: 'proxyWorkbenchChecks', icon: 'fa:tasks',
			group: ['transform'], version: 1, description: 'Read one run or explicitly check saved private members',
			defaults: { name: 'Proxy Workbench Checks' }, inputs: ['main'], outputs: ['main'],
			credentials: [{ name: CREDENTIAL, required: true }],
			properties: [
				{ displayName: 'Operation', name: 'operation', type: 'options', noDataExpression: true,
					default: 'progress', options: [
						{ name: 'Run Progress', value: 'progress', action: 'Read run progress and ETA' },
						{ name: 'Start Private Check', value: 'start', action: 'Check saved members without collecting sources' },
					] },
				{ displayName: 'Run Job ID', name: 'jobId', type: 'string', default: '', required: true,
					displayOptions: { show: { operation: ['progress'] } } },
				{ displayName: 'Enable Checks for the Approved Collection and Profile', name: 'allowRun',
					type: 'boolean', noDataExpression: true, default: false, displayOptions: start },
				{ displayName: 'Stable Request ID', name: 'requestId', type: 'string', default: '', required: true,
					description: 'Reuse this value for the same event. Use a new value for a new check.', displayOptions: start },
				...['maxItems', 'maxSeconds', 'want'].map((name, i) => ({
					displayName: ['Maximum Members', 'Maximum Seconds', 'Wanted Matches'][i],
					name, type: 'number', noDataExpression: true, default: [10, 30, 1][i], displayOptions: start,
					typeOptions: { minValue: 1, maxValue: [100, 120, 100][i], numberPrecision: 0 },
				})),
			],
		};
	}

	async execute() {
		const items = this.getInputData();
		if (!items.length) return [[]];
		try {
			if (items.length !== 1) throw new CheckError('single_item_required');
			const operation = this.getNodeParameter('operation', 0);
			let json;
			if (operation === 'start') {
				json = await submit(this);
			} else if (operation === 'progress') {
				const id = this.getNodeParameter('jobId', 0);
				if (!matches(id, JOB)) throw new CheckError('invalid_job');
				const scope = await savedScope(this);
				json = progress(await ProxyWorkbench.jobRequest(scope, '/v1/jobs/' + id + '?progress=true&eta=true'), id, scope);
			} else throw new CheckError('invalid_operation');
			return [[{ json, pairedItem: { item: 0 } }]];
		} catch (error) {
			const code = error instanceof CheckError ? error.message : ProxyWorkbench.requestError(error);
			if (this.continueOnFail()) return [[{ json: { error: code }, pairedItem: { item: 0 } }]];
			throw new Error(code);
		}
	}
}

module.exports = { ProxyWorkbenchChecks };

'use strict';

const { createHash } = require('node:crypto');
const { ProxyWorkbench } = require('./ProxyWorkbench.node.js');

const CREDENTIAL = 'proxyWorkbenchJobsApi';
const STATES = new Set(['created', 'queued', 'running', 'paused', 'succeeded', 'partial', 'failed', 'cancelled', 'timed_out']);
const REASONS = new Set(['cli_batch_journal', 'paused', 'not_running', 'collecting', 'awaiting_checkpoint',
	'insufficient_samples', 'no_goal', 'target_unreachable', 'no_matches']);
const JOB = /^job-[a-f0-9]{16}$/;
const ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;
const CONTROL_STATES = { pause: 'paused', resume: 'queued', cancel: 'cancelled' };
const CONTROLS = Object.keys(CONTROL_STATES);
const count = n => Number.isSafeInteger(n) && n >= 0;
const matches = (v, pattern) => typeof v === 'string' && pattern.test(v);

class CheckError extends Error {
	constructor(code, details = {}) {
		super(code);
		this.details = details;
	}
}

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
	const result = { job_id: id, state, phase, total: progress.total, finished: progress.finished,
		unfinished: progress.unfinished, eta: forecast };
	if (state === 'paused' && ['paused_by_user', 'heartbeat_timeout'].includes(value.pause_reason)) {
		result.pause_reason = value.pause_reason;
	}
	if (['RATE_LIMITED', 'TARGET_UNAVAILABLE'].includes(value.stop_reason)) {
		const statuses = value.stop_reason === 'RATE_LIMITED' ? [429] : [502, 503, 504];
		if (value.target_status != null && !statuses.includes(value.target_status)) throw new CheckError('invalid_response');
		result.stop_reason = value.stop_reason;
		if (value.target_status != null) result.target_status = value.target_status;
		if (value.next_attempt_at != null) {
			if (!Number.isFinite(value.next_attempt_at) || value.next_attempt_at <= 0 ||
					value.next_attempt_at >= 8.64e12) throw new CheckError('invalid_response');
			result.next_attempt_at = value.next_attempt_at;
		}
	}
	return result;
}

async function privateCollection(scope) {
	const collection = await ProxyWorkbench.jobRequest(scope, '/v1/collections/' + scope.collectionId);
	if (collection.id !== scope.collectionId || collection.kind !== 'private' || collection.archived_at !== null) {
		throw new CheckError('invalid_scope');
	}
}

function validAddress(value) {
	// Only the canonical scheme, host and explicit port. Never copy userinfo, paths or query strings.
	if (typeof value !== 'string' || value.length > 512) return false;
	const match = /^(http[s]?|socks4|socks5h?):\/\/(\[[a-f0-9:]+\]|[a-z0-9.-]{1,253}):([1-9][0-9]{0,4})$/.exec(value);
	if (!match || Number(match[3]) > 65535) return false;
	const host = match[2];
	if (host.startsWith('[')) {
		if (match[1] === 'socks4') return false;
	} else if (!host.split('.').every(label => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label))) {
		return false;
	}
	try { return new URL('http://' + host).hostname === host; } catch { return false; }
}

function freshRows(text, jobId, expected) {
	const stream = 'results:' + jobId;
	const records = text ? text.slice(0, -2).split('\n\n') : [];
	if ((text && !text.endsWith('\n\n')) || records.length !== expected) throw new CheckError('incomplete_results');
	let previous = 0;
	const now = Date.now() / 1000;
	const seen = new Set(), rows = [];
	for (const record of records) {
		const lines = record.split('\n');
		if (lines.length !== 3 || lines[1] !== 'event: check.result' || !lines[2].startsWith('data: ')) {
			throw new CheckError('invalid_response');
		}
		let event;
		try { event = JSON.parse(lines[2].slice(6)); } catch { throw new CheckError('invalid_response'); }
		if (event?.stream !== stream || event.job_id !== jobId || event.type !== 'check.result' ||
				!count(event.seq) || event.seq <= previous) throw new CheckError('invalid_response');
		previous = event.seq;
		const cursor = Buffer.from(JSON.stringify({ d: '', n: event.seq, s: stream })).toString('base64url');
		const data = event.data;
		if (lines[0] !== 'id: ' + cursor || !validAddress(data?.proxy) || seen.has(data.proxy) ||
				!['done', 'unreachable'].includes(data.state) || typeof data.reused !== 'boolean') {
			throw new CheckError('invalid_response');
		}
		seen.add(data.proxy);
		const { proxy, checked_at, valid_until } = data;
		if (data.state === 'done' && data.passed === true && !data.reused &&
				(data.confirmed === undefined || data.confirmed === true) &&
				Number.isFinite(checked_at) && Number.isFinite(valid_until) &&
				0 < checked_at && checked_at <= now && now < valid_until && valid_until < 8.64e12) {
			rows.push({ proxy, checked_at, valid_until });
		}
	}
	return rows;
}

const countryCode = code => matches(code, /^[A-Z]{2}$/) && code !== 'ZZ';

function searchCountries(context) {
	if (context.getNodeParameter('privateFind', 0, false) !== true) return null;
	const text = context.getNodeParameter('countries', 0, '');
	if (typeof text !== 'string' || text.length > 512) throw new CheckError('invalid_countries');
	if (!text.trim()) return [];
	const codes = text.split(',').map(code => code.trim().toUpperCase());
	if (!codes.every(countryCode)) throw new CheckError('invalid_countries');
	return [...new Set(codes)].sort();
}

function sameCountries(actual, expected) {
	return Array.isArray(actual) && actual.length === expected.length &&
		actual.every((code, index) => code === expected[index]);
}

async function searchResults(job, id, scope, countries, single, limit) {
	const filters = job.scope?.filters;
	if (job.id !== id || job.kind !== 'run' || job.no_sources !== true || filters?.no_sources !== true ||
			![job, job.scope].every(s => s.collection_id === scope.collectionId &&
				s.profile_id === scope.profileId && s.profile_revision === scope.profileRevision) ||
			!matches(filters.find_request, /^[a-f0-9]{64}$/) || !sameCountries(filters.countries, countries)) {
		throw new CheckError('invalid_scope');
	}
	if (!['succeeded', 'partial', 'timed_out'].includes(job.state)) throw new CheckError('run_not_succeeded');
	const { items, as_of, found, missing, reused } = job.matches ?? {};
	const receivedMs = Date.now();
	let now = receivedMs / 1000;
	// API timestamps have sub-millisecond precision and Date.now() ticks coarsely
	// on Windows. Wait once only for a small lead, then strictly recheck all fields.
	if (Number.isFinite(as_of) && as_of > now) {
		const leadMs = as_of * 1000 - receivedMs;
		if (leadMs > 32) throw new CheckError('invalid_response');
		await new Promise(resolve => setTimeout(resolve, Math.ceil(leadMs) + 17));
		now = Date.now() / 1000;
		// If the snapshot initially appeared to come from the future,
		// require the local clock to have advanced past it.
		if (now <= as_of) throw new CheckError('invalid_response');
	}
	if (!count(filters.want) || filters.want < 1 || filters.want > 1000 ||
			!Array.isArray(items) || found !== items.length || !count(missing) || found + missing !== filters.want ||
			!Number.isFinite(as_of) || as_of <= 0 || as_of > now || !count(reused)) throw new CheckError('invalid_response');
	const seen = new Set(), fresh = [];
	let reuseCount = 0;
	for (const item of items) {
		const { proxy, country, checked_at, valid_until, reused } = item ?? {};
		if (!validAddress(proxy) || seen.has(proxy) || typeof reused !== 'boolean' ||
				(country !== null && !countryCode(country)) || (countries.length && !countries.includes(country)) ||
				!Number.isFinite(checked_at) || checked_at <= 0 || checked_at > as_of ||
				!Number.isFinite(valid_until) || valid_until <= as_of || valid_until >= 8.64e12) {
			throw new CheckError('invalid_response');
		}
		seen.add(proxy);
		if (reused) reuseCount++;
		if (valid_until > now) fresh.push({ proxy, country, checked_at, valid_until, reused });
	}
	if (reuseCount !== reused) throw new CheckError('invalid_response');
	const summary = { state: job.state, requested: filters.want, found: fresh.length,
		missing: filters.want - fresh.length, as_of };
	if (!single) return { ...summary, count: Math.min(fresh.length, limit), items: fresh.slice(0, limit) };
	if (!fresh.length) throw new CheckError('no_fresh_results', summary);
	return { ...summary, ...fresh[0] };
}

async function results(context, single) {
	if (context.getNodeParameter('allowResults', 0) !== true) throw new CheckError('results_disabled');
	const limit = single ? 1 : context.getNodeParameter('resultLimit', 0);
	if (!count(limit) || limit < 1 || limit > 100) throw new CheckError('invalid_limits');
	const id = context.getNodeParameter('jobId', 0);
	if (!matches(id, JOB)) throw new CheckError('invalid_job');
	const countries = searchCountries(context);
	const scope = await savedScope(context);
	await privateCollection(scope);
	const path = '/v1/jobs/' + id;
	if (countries !== null) {
		const job = await ProxyWorkbench.jobRequest(scope, path + '?matches=true');
		return searchResults(job, id, scope, countries, single, limit);
	}
	async function snapshot() {
		const job = await ProxyWorkbench.jobRequest(scope, path + '?progress=true&eta=true');
		const summary = progress(job, id, scope);
		if (job.no_sources !== true || job.scope?.filters?.no_sources !== true ||
				job.scope.collection_id !== scope.collectionId || job.scope.profile_id !== scope.profileId ||
				job.scope.profile_revision !== scope.profileRevision) throw new CheckError('invalid_scope');
		if (Object.hasOwn(job.scope.filters, 'find_request')) throw new CheckError('invalid_scope');
		if (job.state !== 'succeeded') throw new CheckError('run_not_succeeded');
		if (!matches(job.input_digest, /^[a-f0-9]{64}$/) || !count(job.checked) ||
				job.checked > summary.total || summary.total > 100) throw new CheckError('incomplete_results');
		return { digest: job.input_digest, checked: job.checked };
	}
	const first = await snapshot();
	const text = await ProxyWorkbench.jobRequest(scope, path + '/results?wait_s=0&limit=101');
	// Check authorization and the pinned run again before releasing any address.
	const last = await snapshot();
	if (first.digest !== last.digest || first.checked !== last.checked) throw new CheckError('invalid_response');
	const items = freshRows(text, id, first.checked).slice(0, limit);
	if (!single) return { count: items.length, items };
	if (!items.length) throw new CheckError('no_fresh_results');
	return items[0];
}

function operationKey(context, requestId, domain) {
	if (!matches(requestId, ID)) throw new CheckError('invalid_request_id');
	const workflow = context.getWorkflow().id;
	const node = context.getNode();
	if (!workflow || !(node.id || node.name)) throw new CheckError('invalid_request_id');
	const identity = [domain, workflow, node.id || node.name, requestId];
	return createHash('sha256').update(JSON.stringify(identity)).digest('hex');
}

async function controlRun(context, action) {
	const get = name => context.getNodeParameter(name, 0);
	if (get('allowControl') !== true || (action === 'cancel' && get('confirmCancel') !== true)) {
		throw new CheckError('control_disabled');
	}
	const id = get('controlJobId');
	if (!matches(id, JOB)) throw new CheckError('invalid_job');
	// A changed action or job under the same request ID must cause a conflict.
	// The API saves a durable receipt even for a no-op on a single batch member.
	const key = operationKey(context, get('requestId'), 'n8n-workbench-control-v1');
	const scope = await savedScope(context);
	await privateCollection(scope);
	async function snapshot() {
		const job = await ProxyWorkbench.jobRequest(scope, '/v1/jobs/' + id + '?progress=true&eta=true');
		const summary = progress(job, id, scope);
		if (job.no_sources !== true || job.scope?.filters?.no_sources !== true ||
				job.scope.collection_id !== scope.collectionId || job.scope.profile_id !== scope.profileId ||
				job.scope.profile_revision !== scope.profileRevision || Object.hasOwn(job.scope.filters, 'cli_run') ||
				job.scope.filters.interactive_recheck || !matches(job.input_digest, /^[a-f0-9]{64}$/)) {
			throw new CheckError('invalid_scope');
		}
		return { summary, digest: job.input_digest };
	}
	const before = await snapshot();
	const { next_attempt_at, target_status, stop_reason } = before.summary;
	if (action === 'resume' && next_attempt_at > Date.now() / 1000) {
		throw new CheckError('service_wait', { next_attempt_at, target_status, stop_reason, state: before.summary.state });
	}
	let receipt;
	try {
		const reply = await ProxyWorkbench.jobRequest(scope, '/v1/jobs/batch', { action, job_ids: [id] }, key);
		if (reply.action !== action || !Array.isArray(reply.items) || reply.items.length !== 1 ||
				reply.items[0]?.job_id !== id) throw new CheckError('control_unknown');
		receipt = reply.items[0];
	} catch (error) {
		if (error instanceof CheckError) throw error;
		const code = ProxyWorkbench.requestError(error);
		if (['access_denied', 'request_conflict', 'control_unavailable', 'incompatible_api',
				'monitor_limit', 'service_limit'].includes(code)) throw error;
		throw new CheckError('control_unknown', { retry_after_s: ProxyWorkbench.requestDelay(error) });
	}
	if (receipt.status === 404) throw new CheckError('job_unavailable');
	if (receipt.status === 409) {
		throw new CheckError(receipt.code === 'E_STATE_JOB_TRANSITION' ? 'invalid_transition' : 'control_refused');
	}
	if (receipt.status !== 200 || receipt.state !== CONTROL_STATES[action] || typeof receipt.changed !== 'boolean') {
		throw new CheckError('control_unknown');
	}
	// The receipt can be a replay. Only a fresh scoped read describes current progress.
	let after;
	try {
		after = await snapshot();
	} catch (error) {
		if (ProxyWorkbench.requestError(error) === 'access_denied' ||
				(error instanceof CheckError && error.message === 'invalid_scope')) throw error;
		throw new CheckError('control_unknown', { retry_after_s: ProxyWorkbench.requestDelay(error) });
	}
	if (before.digest !== after.digest) throw new CheckError('control_unknown');
	return { ...after.summary, control: { action, receipt_state: receipt.state, receipt_changed: receipt.changed } };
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
	const countries = searchCountries(context);
	const { collectionId, profileId, profileRevision } = scope;
	const jobs = await ProxyWorkbench.jobRequest(scope, '/v1/jobs?compact=true&limit=1');
	if (!count(jobs.total) || !Array.isArray(jobs.items) || jobs.items.length !== Math.min(jobs.total, 1)) {
		throw new CheckError('invalid_response');
	}
	await privateCollection(scope);
	// Keep the same key if limits change. The API must reject a changed body under a used key.
	const requestKey = operationKey(context, requestId, 'n8n-workbench-v1');
	const body = {
		collection_id: collectionId, profile_id: profileId, profile_revision: profileRevision,
		no_sources: true, max_seconds: seconds, workers: 2, rate: 2,
		want, budget: { max_items: items, max_requests: Math.min(100, 4 * items), max_bytes: 4194304 },
	};
	if (countries === null) Object.assign(body, { reuse_fresh: false, max_per_host: 1, cancel_on_goal: true });
	else {
		body.private_find = true;
		if (countries.length) body.countries = countries.join(',');
	}
	const job = await ProxyWorkbench.jobRequest(scope, '/v1/checks/run', body, requestKey);
	if (job.no_sources !== true) throw new CheckError('incompatible_api');
	if (countries !== null && (job.private_find !== true || job.want !== want ||
			job.profile_id !== profileId || job.profile_revision !== profileRevision ||
			!sameCountries(job.countries, countries))) throw new CheckError('incompatible_api');
	if (job.kind !== 'run' || job.collection_id !== collectionId || !matches(job.job_id, JOB) || !STATES.has(job.state)) {
		throw new CheckError('invalid_response');
	}
	return { job_id: job.job_id, state: job.state };
}

const start = { show: { operation: ['start'] } };
class ProxyWorkbenchChecks {
	// This entry point has no operation, caller-supplied job ID or output switch.
	static async pinnedProgress(context) {
		try {
			const scope = await savedScope(context);
			const id = scope.toolJobId;
			if (!matches(id, JOB)) throw new CheckError('invalid_job');
			const job = await ProxyWorkbench.jobRequest(scope, '/v1/jobs/' + id + '?progress=true&eta=true');
			if (job.no_sources !== true) throw new CheckError('invalid_scope');
			const { state, phase, total, finished, unfinished, eta } = progress(job, id, scope);
			return { state, phase, total, finished, unfinished, eta };
		} catch (error) {
			const code = error instanceof CheckError ? error.message : ProxyWorkbench.requestError(error);
			throw ProxyWorkbench.nodeError(context, code, 0, new Error(code));
		}
	}

	constructor() {
		this.description = {
			displayName: 'Proxy Workbench Checks', name: 'proxyWorkbenchChecks', icon: 'fa:tasks',
			group: ['transform'], version: 1, description: 'Read, start or control an approved private run',
			defaults: { name: 'Proxy Workbench Checks' }, inputs: ['main'], outputs: ['main'],
			credentials: [{ name: CREDENTIAL, required: true }],
			properties: [
				{ displayName: 'Operation', name: 'operation', type: 'options', noDataExpression: true,
					default: 'progress', options: [
						{ name: 'Run Progress', value: 'progress', action: 'Read run progress and ETA' },
						{ name: 'Start Private Check', value: 'start', action: 'Check saved members without collecting sources' },
						{ name: 'Pause Run', value: 'pause', action: 'Pause one private run' },
						{ name: 'Resume Run', value: 'resume', action: 'Resume one paused private run' },
						{ name: 'Cancel Run', value: 'cancel', action: 'Cancel one private run' },
						{ name: 'Take One', value: 'takeOne', action: 'Read one fresh passing private result' },
						{ name: 'Get List', value: 'getList', action: 'Read fresh passing private results' },
					] },
				{ displayName: 'Private Find', name: 'privateFind', type: 'boolean', default: false,
					description: 'Search approved manual and imported members, including still valid saved results',
					noDataExpression: true, displayOptions: { show: { operation: ['start', 'takeOne', 'getList'] } } },
				{ displayName: 'Countries', name: 'countries', type: 'string', default: '', placeholder: 'DE,NL',
					description: 'Comma-separated endpoint country codes. Use the same filter as the search. Blank means all.',
					noDataExpression: true, displayOptions: { show: { operation: ['start', 'takeOne', 'getList'], privateFind: [true] } } },
				{ displayName: 'Run Job ID', name: 'jobId', type: 'string', default: '', required: true,
					displayOptions: { show: { operation: ['progress', 'takeOne', 'getList'] } } },
				{ displayName: 'Pinned Run Job ID', name: 'controlJobId', type: 'string', default: '', required: true,
					noDataExpression: true, displayOptions: { show: { operation: CONTROLS } } },
				{ displayName: 'Allow This Action on the Pinned Run', name: 'allowControl', type: 'boolean',
					default: false, noDataExpression: true, displayOptions: { show: { operation: CONTROLS } } },
				{ displayName: 'Confirm Cancellation Cannot Be Resumed', name: 'confirmCancel', type: 'boolean',
					default: false, noDataExpression: true, displayOptions: { show: { operation: ['cancel'] } } },
				{ displayName: 'Allow Private Addresses in Workflow Output', name: 'allowResults', type: 'boolean',
					noDataExpression: true, default: false, displayOptions: { show: { operation: ['takeOne', 'getList'] } } },
				{ displayName: 'Maximum Results', name: 'resultLimit', type: 'number', default: 10,
					noDataExpression: true, typeOptions: { minValue: 1, maxValue: 100, numberPrecision: 0 },
					displayOptions: { show: { operation: ['getList'] } } },
				{ displayName: 'Enable Checks for the Approved Collection and Profile', name: 'allowRun',
					type: 'boolean', noDataExpression: true, default: false, displayOptions: start },
				{ displayName: 'Stable Request ID', name: 'requestId', type: 'string', default: '', required: true,
					description: 'Reuse only for the same event. Change it for every new action.',
					displayOptions: { show: { operation: ['start', ...CONTROLS] } } },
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
			} else if (CONTROLS.includes(operation)) {
				json = await controlRun(this, operation);
			} else if (operation === 'takeOne' || operation === 'getList') {
				json = await results(this, operation === 'takeOne');
			} else if (operation === 'progress') {
				const id = this.getNodeParameter('jobId', 0);
				if (!matches(id, JOB)) throw new CheckError('invalid_job');
				const scope = await savedScope(this);
				json = progress(await ProxyWorkbench.jobRequest(scope, '/v1/jobs/' + id + '?progress=true&eta=true'), id, scope);
			} else throw new CheckError('invalid_operation');
			return [[{ json, pairedItem: { item: 0 } }]];
		} catch (error) {
			const code = error instanceof CheckError ? error.message : ProxyWorkbench.requestError(error);
			const details = error instanceof CheckError ? error.details : {};
			const delay = ProxyWorkbench.requestDelay(error);
			if (delay !== undefined) details.retry_after_s = delay;
			if (this.continueOnFail()) return [[{ json: { error: code, ...details }, pairedItem: { item: 0 } }]];
			throw ProxyWorkbench.nodeError(this, code, 0, new Error(code));
		}
	}
}

module.exports = { ProxyWorkbenchChecks };

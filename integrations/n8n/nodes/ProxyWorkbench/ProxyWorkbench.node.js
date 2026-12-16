'use strict';
/**
 * Read-only n8n node for a Proxy Workbench instance on this machine.
 *
 * The separate Checks node shares the bounded transport below. Only its
 * fixed API routes accept an API key. Gateway credentials never leave /status.
 */
const http = require('node:http');
const { createHash } = require('node:crypto');

const HOST = '127.0.0.1';
const MAX_BODY = 256 * 1024;
const TIMEOUT_MS = 3000;
const PER_MINUTE = 30;
const CREDENTIAL = 'proxyWorkbenchGatewayApi';
const GATEWAY_USER = 'workbench';

const ERRORS = new Set([
	'invalid_port', 'monitor_limit', 'access_denied', 'service_limit', 'service_unavailable',
	'response_limit', 'invalid_response', 'unavailable', 'invalid_event', 'invalid_minimum',
	'incompatible_api', 'request_conflict', 'control_unavailable',
]);
const GATEWAY_FIELDS = ['connections', 'failed', 'retries', 'active', 'proxies', 'available', 'resting'];
const HEALTH_STATES = new Set(['ok', 'error']);

let NodeOperationError = null;
try {
	// Present inside n8n. Outside it a plain Error carries the same code.
	({ NodeOperationError } = require('n8n-workflow'));
} catch (error) {
	NodeOperationError = null;
}

class MonitorError extends Error {
	constructor(code, retryAfter) {
		super(code);
		this.name = 'MonitorError';
		this.code = ERRORS.has(code) ? code : 'invalid_response';
		if (typeof retryAfter === 'string' && /^[0-9]{1,10}$/.test(retryAfter)) {
			this.retryAfter = Number(retryAfter);
		}
	}
}

/** Rolling one-minute request budget shared by every execution in this process. */
const recent = [];
function takeSlot(now) {
	while (recent.length && recent[0] <= now - 60000) recent.shift();
	if (recent.length >= PER_MINUTE) return false;
	recent.push(now);
	return true;
}

function checkPort(value) {
	if (typeof value !== 'number' || !Number.isInteger(value) || value < 1 || value > 65535) {
		throw new MonitorError('invalid_port');
	}
	return value;
}

/** One bounded loopback request. API and gateway credentials never mix. */
function readLocal(port, path, password, apiKey, body, requestKey) {
	checkPort(port);
	const submit = path === '/v1/checks/run';
	const control = path === '/v1/jobs/batch';
	const stream = /^\/v1\/jobs\/(job-[a-f0-9]{16})\/results\?wait_s=0&limit=101$/.exec(path);
	if (apiKey !== undefined) {
		if (typeof apiKey !== 'string' || !/^[!-~]{1,4096}$/.test(apiKey) || password ||
			!(submit || control || stream || path === '/v1/jobs?compact=true&limit=1' ||
				/^\/v1\/collections\/[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/.test(path) ||
				/^\/v1\/jobs\/job-[a-f0-9]{16}\?(?:progress=true&eta=true|matches=true)$/.test(path))) {
			throw new MonitorError('access_denied');
		}
	} else if (path !== '/v1/health' && path !== '/status') throw new MonitorError('invalid_response');
	if (password && path !== '/status') throw new MonitorError('access_denied');
	if (!takeSlot(Date.now())) return Promise.reject(new MonitorError('monitor_limit'));
	const headers = { Accept: 'application/json', 'Accept-Encoding': 'identity', Connection: 'close' };
	if (stream) headers.Accept = 'text/event-stream';
	if (apiKey) headers.Authorization = 'Bearer ' + apiKey;
	let payload;
	if (submit || control) {
		if (typeof requestKey !== 'string' || !/^[a-f0-9]{64}$/.test(requestKey) ||
				(submit && body?.no_sources !== true)) throw new MonitorError('invalid_response');
		if (control && (!['pause', 'resume', 'cancel'].includes(body?.action) ||
				!Array.isArray(body.job_ids) || body.job_ids.length !== 1 || typeof body.job_ids[0] !== 'string' ||
				!/^job-[a-f0-9]{16}$/.test(body.job_ids[0]) || Object.keys(body).length !== 2)) {
			throw new MonitorError('invalid_response');
		}
		payload = JSON.stringify(body);
		headers['Content-Type'] = 'application/json';
		headers['Content-Length'] = Buffer.byteLength(payload);
		headers['Idempotency-Key'] = requestKey;
	}
	if (password) {
		headers['Proxy-Authorization'] = 'Basic ' +
			Buffer.from(`${GATEWAY_USER}:${password}`, 'utf8').toString('base64');
	}
	return new Promise((resolve, reject) => {
		let settled = false;
		let request = null;
		const finish = (error, value, retryAfter) => {
			if (settled) return;
			settled = true;
			clearTimeout(deadline);
			if (request) request.destroy();
			if (error) reject(new MonitorError(error, retryAfter));
			else resolve(value);
		};
		// Covers a slowly dripping body too, not only an idle socket.
		const deadline = setTimeout(() => finish('unavailable'), TIMEOUT_MS);
		try {
			request = http.request({
				host: HOST, family: 4, port, path, method: submit || control ? 'POST' : 'GET', headers,
				// A private agent: no keep-alive and no proxy taken from the environment.
				agent: new http.Agent({ keepAlive: false, maxSockets: 1 }),
				timeout: TIMEOUT_MS,
			}, (response) => {
				const status = response.statusCode;
				const retryAfter = response.headers['retry-after'];
				if (status === 401 || status === 403 || status === 407) return finish('access_denied');
				if (status === 429) return finish('service_limit', null, retryAfter);
				if (status === 503) return finish('service_unavailable', null, retryAfter);
				if (control && (status === 404 || status === 405)) return finish('control_unavailable');
				if (apiKey && status === 400) return finish('incompatible_api');
				if (apiKey && status === 409) return finish('request_conflict', null, retryAfter);
				if (status !== (submit ? 202 : 200)) return finish('service_unavailable');
				const length = response.headers['content-length'];
				if (stream && (response.headers['x-workbench-stream'] !== 'results:' + stream[1] ||
						response.headers['content-type']?.split(';')[0] !== 'text/event-stream' ||
						(response.headers['content-encoding'] || 'identity') !== 'identity')) {
					return finish('invalid_response');
				}
				if ((!stream || length !== undefined) && (typeof length !== 'string' || !/^[0-9]{1,7}$/.test(length)
						|| (!stream && Number(length) === 0) || Number(length) > MAX_BODY)) {
					return finish('response_limit');
				}
				const expected = length === undefined ? null : Number(length);
				const chunks = [];
				let size = 0;
				response.on('data', (chunk) => {
					size += chunk.length;
					if (size > MAX_BODY) return finish('response_limit');
					if (expected !== null && size > expected) return finish('invalid_response');
					chunks.push(chunk);
				});
				response.on('error', () => finish('unavailable'));
				response.on('aborted', () => finish('unavailable'));
				response.on('end', () => {
					if (!response.complete || (expected !== null && size !== expected)) return finish('invalid_response');
					let value;
					try {
						const text = new TextDecoder('utf-8', { fatal: true }).decode(Buffer.concat(chunks, size));
						if (stream) return finish(null, text);
						value = JSON.parse(text);
					} catch (error) {
						return finish('invalid_response');
					}
					if (value === null || typeof value !== 'object' || Array.isArray(value) ||
							(apiKey && Object.hasOwn(value, 'error'))) {
						return finish('invalid_response');
					}
					finish(null, value);
				});
			});
		} catch (error) {
			return finish('unavailable');
		}
		request.on('timeout', () => finish('unavailable'));
		request.on('error', () => finish('unavailable'));
		request.end(payload);
	});
}

function counters(value, fields) {
	const result = {};
	for (const key of fields) {
		if (!Object.prototype.hasOwnProperty.call(value, key)) continue;
		const number = value[key];
		if (typeof number === 'number' && Number.isSafeInteger(number) && number >= 0) result[key] = number;
	}
	return result;
}

async function poolStatus(port) {
	const value = await readLocal(port, '/v1/health', null);
	const result = counters(value, ['available']);
	if (!('available' in result) || !HEALTH_STATES.has(value.state)) throw new MonitorError('invalid_response');
	result.state = value.state;
	return result;
}

async function gatewayStatus(port, password) {
	const result = counters(await readLocal(port, '/status', password), GATEWAY_FIELDS);
	if (!('available' in result)) throw new MonitorError('invalid_response');
	return result;
}

function publicationKey(input) {
	const key = input?.headers?.['idempotency-key'];
	const body = input?.body;
	if (typeof key !== 'string' || !/^[0-9a-f]{64}$/.test(key) ||
			!body || typeof body !== 'object' || Array.isArray(body) || Object.keys(body).length !== 5 ||
			!Number.isFinite(body.published_at) || body.published_at <= 0 || body.published_at >= 8.64e12 ||
			!['scope_candidates', 'checked', 'passed', 'exported'].every(
				field => Number.isSafeInteger(body[field]) && body[field] >= 0) || body.passed > body.checked) {
		throw new MonitorError('invalid_event');
	}
	return key;
}

// Concurrent executions can receive separate copies of the same node's
// static data. Share receipts only while those executions overlap.
const publicationRuns = new Map();
const HISTORY = 64;

async function checkPublications(context, items) {
	const state = context.getWorkflowStaticData('node');
	const workflow = context.getWorkflow?.()?.id;
	const node = context.getNode();
	const manual = context.getMode() === 'manual';
	const scope = manual ? {} : workflow ? JSON.stringify([workflow, node.id || node.name]) : state;
	const group = publicationRuns.get(scope) || { users: 0, sequence: 0, history: [] };
	publicationRuns.set(scope, group);
	group.users++;
	try {
		const batch = { group, checks: [] };
		const result = await ProxyWorkbench.executeItems.call(context, items, batch);
		// No await during commit. A failed batch has not consumed any event.
		if (!batch.checks.length) return result;
		const saved = Array.isArray(state.recentPublications) ? state.recentPublications.slice(-HISTORY) : [];
		const history = new Set([...saved, state.lastPublication]
			.filter(key => typeof key === 'string' && /^[0-9a-f]{64}$/.test(key)));
		for (const key of group.history) {
			history.delete(key);
			history.add(key);
		}
		const latest = batch.checks[batch.checks.length - 1];
		if (!group.latest || latest.sequence > group.latest.sequence) group.latest = latest;
		for (const { key, pool, json } of batch.checks) {
			// A slower reply for the previous generation cannot move the cursor back.
			if (key !== pool.key || key !== group.latest.pool.key) continue;
			Object.assign(json, { current: true, firstSeen: !history.has(key) }, pool.counts);
			history.delete(key);
			history.add(key);
		}
		if (history.size && !manual) {
			group.history = [...history].slice(-HISTORY);
			state.recentPublications = group.history;
			state.lastPublication = group.history[group.history.length - 1];
		}
		return result;
	} finally {
		if (--group.users === 0) publicationRuns.delete(scope);
	}
}

class ProxyWorkbench {
	static jobRequest(credentials, path, body, requestKey) {
		return readLocal(credentials.apiPort, path, null, credentials.apiKey, body, requestKey);
	}

	static requestError(error) {
		return error instanceof MonitorError ? error.code : 'unavailable';
	}

	static requestDelay(error) {
		return error instanceof MonitorError ? error.retryAfter : undefined;
	}

	// Shared with the polling trigger. A missing or unreadable publication
	// must never look like a verified empty pool.
	static async currentPool(port, minimum) {
		if (!Number.isSafeInteger(minimum) || minimum < 1) throw new MonitorError('invalid_minimum');
		const value = await readLocal(port, '/v1/health', null);
		if (value.state !== 'ok' || value.reader_state !== 'ok') throw new MonitorError('unavailable');
		const { available, generation } = value;
		if (!Number.isSafeInteger(available) || available < 0 || typeof generation !== 'string' ||
				generation.length > 128 || !/^\.generation-[A-Za-z0-9-]{8,}$/.test(generation)) {
			throw new MonitorError('invalid_response');
		}
		const key = createHash('sha256').update(generation, 'ascii').digest('hex');
		return { key, counts: { available, minimum, below: available < minimum } };
	}

	constructor() {
		this.description = {
			displayName: 'Proxy Workbench',
			name: 'proxyWorkbench',
			icon: 'fa:heartbeat',
			group: ['input'],
			version: 1,
			subtitle: '={{$parameter["operation"] === "gateway" ? "Gateway counters" : $parameter["operation"] === "publication" ? "Check publication event" : "Pool health"}}',
			description: 'Read health and aggregate counters from Proxy Workbench on 127.0.0.1',
			defaults: { name: 'Proxy Workbench' },
			inputs: ['main'],
			outputs: ['main'],
			credentials: [{
				name: CREDENTIAL,
				required: true,
				displayOptions: { show: { operation: ['gateway'], authentication: ['gatewayPassword'] } },
			}],
			properties: [
				{
					displayName: 'Operation',
					name: 'operation',
					type: 'options',
					noDataExpression: true,
					default: 'pool',
					options: [
						{
							name: 'Pool Health',
							value: 'pool',
							description: 'GET /v1/health: service state and the number available',
							action: 'Read pool health',
						},
						{
							name: 'Gateway Counters',
							value: 'gateway',
							description: 'GET /status: aggregate gateway counters, without addresses',
							action: 'Read gateway counters',
						},
						{
							name: 'Check Publication Event',
							value: 'publication',
							description: 'Check a local export event against the active pool and its fresh count',
							action: 'Check a publication event',
						},
					],
				},
				{
					displayName: 'API Port',
					name: 'apiPort',
					type: 'number',
					default: 8765,
					typeOptions: { minValue: 1, maxValue: 65535, numberPrecision: 0 },
					description: 'Port of the local Workbench API on 127.0.0.1',
					displayOptions: { show: { operation: ['pool', 'publication'] } },
				},
				{
					displayName: 'Minimum Available',
					name: 'minimum',
					type: 'number',
					default: 5,
					typeOptions: { minValue: 1, numberPrecision: 0 },
					displayOptions: { show: { operation: ['publication'] } },
				},
				{
					displayName: 'Gateway Port',
					name: 'gatewayPort',
					type: 'number',
					default: 8899,
					typeOptions: { minValue: 1, maxValue: 65535, numberPrecision: 0 },
					description: 'Port of the local Workbench gateway on 127.0.0.1',
					displayOptions: { show: { operation: ['gateway'] } },
				},
				{
					displayName: 'Authentication',
					name: 'authentication',
					type: 'options',
					default: 'none',
					options: [
						{ name: 'None', value: 'none' },
						{ name: 'Gateway Password', value: 'gatewayPassword' },
					],
					displayOptions: { show: { operation: ['gateway'] } },
				},
			],
		};
	}

	async execute() {
		const items = this.getInputData();
		if (items.length && this.getNodeParameter('operation', 0) === 'publication') {
			return checkPublications(this, items);
		}
		return ProxyWorkbench.executeItems.call(this, items);
	}

	static async executeItems(items, batch) {
		const output = [];
		for (let index = 0; index < items.length; index++) {
			try {
				const operation = this.getNodeParameter('operation', index);
				let json;
				if (operation === 'pool') {
					json = await poolStatus(this.getNodeParameter('apiPort', index));
				} else if (operation === 'publication') {
					const key = publicationKey(items[index].json);
					const sequence = ++batch.group.sequence;
					const pool = await ProxyWorkbench.currentPool(this.getNodeParameter('apiPort', index),
						this.getNodeParameter('minimum', index));
					json = { current: false, firstSeen: false };
					batch.checks.push({ key, pool, sequence, json });
				} else if (operation === 'gateway') {
					let password = null;
					if (this.getNodeParameter('authentication', index) === 'gatewayPassword') {
						const credentials = await this.getCredentials(CREDENTIAL, index);
						password = credentials && typeof credentials.password === 'string' ? credentials.password : '';
						if (!password) throw new MonitorError('access_denied');
					}
					json = await gatewayStatus(this.getNodeParameter('gatewayPort', index), password);
				} else {
					throw new MonitorError('invalid_response');
				}
				output.push({ json, pairedItem: { item: index } });
			} catch (error) {
				// Only the short code leaves the node, never a reply body or a credential.
				const code = error instanceof MonitorError ? error.code : null;
				if (code === null) throw error;
				if (this.continueOnFail()) {
					output.push({ json: { error: code }, pairedItem: { item: index } });
					continue;
				}
				if (NodeOperationError) throw new NodeOperationError(this.getNode(), code, { itemIndex: index });
				throw error;
			}
		}
		return [output];
	}
}

module.exports = { ProxyWorkbench };

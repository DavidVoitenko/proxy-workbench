'use strict';
/**
 * Read-only n8n node for a Proxy Workbench instance on this machine.
 *
 * Only two fixed GET requests exist: `/v1/health` on the local API port and
 * `/status` on the local gateway port, both on 127.0.0.1. No host, URL, path
 * or header is a node parameter. Replies are reduced to the same allowlist of
 * aggregate counters as `proxy_workbench/mcp_status.py`. Redirects are not
 * followed and environment proxy settings are not used.
 */
const http = require('node:http');

const HOST = '127.0.0.1';
const MAX_BODY = 256 * 1024;
const TIMEOUT_MS = 3000;
const PER_MINUTE = 30;
const CREDENTIAL = 'proxyWorkbenchGatewayApi';
const GATEWAY_USER = 'workbench';

const ERRORS = new Set([
	'invalid_port', 'monitor_limit', 'access_denied', 'service_limit', 'service_unavailable',
	'response_limit', 'invalid_response', 'unavailable',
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
	constructor(code) {
		super(code);
		this.name = 'MonitorError';
		this.code = ERRORS.has(code) ? code : 'invalid_response';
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

/** One bounded GET to a fixed loopback path. Resolves to a plain JSON object. */
function readLocal(port, path, password) {
	checkPort(port);
	if (path !== '/v1/health' && path !== '/status') throw new MonitorError('invalid_response');
	if (!takeSlot(Date.now())) return Promise.reject(new MonitorError('monitor_limit'));
	const headers = { Accept: 'application/json', 'Accept-Encoding': 'identity', Connection: 'close' };
	if (password) {
		headers['Proxy-Authorization'] = 'Basic ' +
			Buffer.from(`${GATEWAY_USER}:${password}`, 'utf8').toString('base64');
	}
	return new Promise((resolve, reject) => {
		let settled = false;
		let request = null;
		const finish = (error, value) => {
			if (settled) return;
			settled = true;
			clearTimeout(deadline);
			if (request) request.destroy();
			if (error) reject(new MonitorError(error));
			else resolve(value);
		};
		// Covers a slowly dripping body too, not only an idle socket.
		const deadline = setTimeout(() => finish('unavailable'), TIMEOUT_MS);
		try {
			request = http.request({
				host: HOST, family: 4, port, path, method: 'GET', headers,
				// A private agent: no keep-alive and no proxy taken from the environment.
				agent: new http.Agent({ keepAlive: false, maxSockets: 1 }),
				timeout: TIMEOUT_MS,
			}, (response) => {
				const status = response.statusCode;
				if (status === 401 || status === 403 || status === 407) return finish('access_denied');
				if (status === 429) return finish('service_limit');
				if (status !== 200) return finish('service_unavailable');
				const length = response.headers['content-length'];
				if (typeof length !== 'string' || !/^[0-9]{1,7}$/.test(length)
						|| Number(length) <= 0 || Number(length) > MAX_BODY) {
					return finish('response_limit');
				}
				const expected = Number(length);
				const chunks = [];
				let size = 0;
				response.on('data', (chunk) => {
					size += chunk.length;
					if (size > expected) return finish('invalid_response');
					chunks.push(chunk);
				});
				response.on('error', () => finish('unavailable'));
				response.on('aborted', () => finish('unavailable'));
				response.on('end', () => {
					if (size !== expected) return finish('invalid_response');
					let value;
					try {
						value = JSON.parse(Buffer.concat(chunks, size).toString('utf8'));
					} catch (error) {
						return finish('invalid_response');
					}
					if (value === null || typeof value !== 'object' || Array.isArray(value)) {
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
		request.end();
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

class ProxyWorkbench {
	constructor() {
		this.description = {
			displayName: 'Proxy Workbench',
			name: 'proxyWorkbench',
			icon: 'fa:heartbeat',
			group: ['input'],
			version: 1,
			subtitle: '={{$parameter["operation"] === "gateway" ? "Gateway counters" : "Pool health"}}',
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
					],
				},
				{
					displayName: 'API Port',
					name: 'apiPort',
					type: 'number',
					default: 8765,
					typeOptions: { minValue: 1, maxValue: 65535, numberPrecision: 0 },
					description: 'Port of the local Workbench API on 127.0.0.1',
					displayOptions: { show: { operation: ['pool'] } },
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
		const output = [];
		for (let index = 0; index < items.length; index++) {
			try {
				const operation = this.getNodeParameter('operation', index);
				let json;
				if (operation === 'pool') {
					json = await poolStatus(this.getNodeParameter('apiPort', index));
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

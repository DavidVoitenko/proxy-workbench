'use strict';

const { ProxyWorkbenchChecks } = require('./ProxyWorkbenchChecks.node.js');

class ProxyWorkbenchRunStatus {
	constructor() {
		this.description = {
			displayName: 'Proxy Workbench Run Status', name: 'proxyWorkbenchRunStatus', icon: 'fa:clock',
			group: ['transform'], version: 1, usableAsTool: true,
			description: 'Read progress and ETA of the single stored-only run pinned by the operator',
			defaults: { name: 'Proxy Workbench Run Status' },
			inputs: ['main'], outputs: ['main'],
			credentials: [{ name: 'proxyWorkbenchJobsApi', required: true }],
			properties: [],
		};
	}

	async execute() {
		// Tool input is untrusted. Only the operator's stored credential selects a run.
		return [[{ json: await ProxyWorkbenchChecks.pinnedProgress(this) }]];
	}
}

module.exports = { ProxyWorkbenchRunStatus };

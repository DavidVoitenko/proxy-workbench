'use strict';

const { ProxyWorkbench } = require('./ProxyWorkbench.node.js');

class ProxyWorkbenchTrigger {
	constructor() {
		this.description = {
			displayName: 'Proxy Workbench Trigger',
			name: 'proxyWorkbenchTrigger',
			icon: 'fa:heartbeat',
			group: ['trigger'],
			version: 1,
			description: 'Trigger when the local pool falls below the minimum or recovers',
			defaults: { name: 'Proxy Workbench Trigger' },
			polling: true,
			inputs: [],
			outputs: ['main'],
			properties: [
				{
					displayName: 'API Port',
					name: 'apiPort',
					type: 'number',
					default: 8765,
					typeOptions: { minValue: 1, maxValue: 65535, numberPrecision: 0 },
				},
				{
					displayName: 'Minimum Available',
					name: 'minimum',
					type: 'number',
					default: 5,
					typeOptions: { minValue: 1, numberPrecision: 0 },
				},
			],
		};
	}

	async poll() {
		const port = this.getNodeParameter('apiPort');
		const minimum = this.getNodeParameter('minimum');
		let counts;
		try {
			({ counts } = await ProxyWorkbench.currentPool(port, minimum));
		} catch (error) {
			if (error?.name !== 'MonitorError') throw error;
			throw ProxyWorkbench.nodeError(this, error.code, undefined, error);
		}
		if (this.getMode() === 'manual') return [[{ json: { event: 'sample', ...counts } }]];

		// Record only successful readings. An outage cannot re-arm a low alert.
		const state = this.getWorkflowStaticData('node');
		const wasBelow = state.apiPort === port && state.below === true;
		state.apiPort = port;
		state.below = counts.below;
		if (wasBelow === counts.below) return null;
		return [[{ json: { event: counts.below ? 'below' : 'recovered', ...counts } }]];
	}
}

module.exports = { ProxyWorkbenchTrigger };

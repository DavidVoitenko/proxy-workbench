'use strict';

class ProxyWorkbenchJobsApi {
	constructor() {
		this.name = 'proxyWorkbenchJobsApi';
		this.displayName = 'Proxy Workbench Jobs API';
		this.documentationUrl = 'https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/automation/n8n.md';
		this.properties = [
			{ displayName: 'Local API Port', name: 'apiPort', type: 'number', default: 8765, required: true,
				typeOptions: { minValue: 1, maxValue: 65535, numberPrecision: 0 } },
			{ displayName: 'Collection-Scoped API Key', name: 'apiKey', type: 'string',
				typeOptions: { password: true }, default: '', required: true },
			{ displayName: 'Private Collection ID', name: 'collectionId', type: 'string', default: '', required: true },
			{ displayName: 'Approved Profile ID', name: 'profileId', type: 'string', default: '', required: true },
			{ displayName: 'Approved Profile Revision', name: 'profileRevision', type: 'number', default: 1,
				typeOptions: { minValue: 1, numberPrecision: 0 }, required: true },
			{ displayName: 'Pinned Job ID for Run Status Tool', name: 'toolJobId', type: 'string', default: '',
				description: 'For the read-only tool only. Leave blank to disable its API requests.' },
		];
	}
}

module.exports = { ProxyWorkbenchJobsApi };

'use strict';
/**
 * Password of the local Proxy Workbench gateway, kept in n8n's credential store.
 * It is sent only as `Proxy-Authorization` with the user name `workbench` to
 * 127.0.0.1 on the configured gateway port. There is no credential test
 * request, so saving the credential opens no connection.
 */
class ProxyWorkbenchGatewayApi {
	constructor() {
		this.name = 'proxyWorkbenchGatewayApi';
		this.displayName = 'Proxy Workbench Gateway API';
		this.documentationUrl = 'https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/automation/n8n.md';
		this.properties = [
			{
				displayName: 'Gateway Password',
				name: 'password',
				type: 'string',
				typeOptions: { password: true },
				default: '',
				required: true,
				description: 'Password of the local gateway, if it requires one',
			},
		];
	}
}

module.exports = { ProxyWorkbenchGatewayApi };

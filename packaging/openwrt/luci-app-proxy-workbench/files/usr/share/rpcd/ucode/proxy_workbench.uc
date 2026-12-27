'use strict';

import { readfile } from 'fs';
import { cursor } from 'uci';

const CTRL = '/usr/bin/proxy-workbench-vpn';
const RUN_STATE = '/var/run/proxy-workbench-vpn/state.json';

function valid_country(val) {
	return type(val) === 'string' && match(val, /^(auto|[A-Z]{2})$/) !== null;
}

function valid_core(val) {
	return val === 'auto' || val === 'sing-box' || val === 'mihomo';
}

function read_json_output(args) {
	let rc = system(args);
	if (rc !== 0) {
		return null;
	}
	return true;
}

function load_status() {
	let u = cursor();
	u.load('proxy_workbench_vpn');
	let enabled = u.get('proxy_workbench_vpn', 'main', 'enabled') === '1';
	let country = u.get('proxy_workbench_vpn', 'main', 'country') || 'auto';
	let kill_switch = u.get('proxy_workbench_vpn', 'main', 'kill_switch') !== '0';
	let core_pref = u.get('proxy_workbench_vpn', 'main', 'core') || 'auto';

	let runtime = {
		state: 'disconnected',
		error: '',
		country: country,
		core: '',
		server_label: '',
		server_host: '',
		kill_switch: kill_switch,
		list_verified: false,
		updated_at: ''
	};

	let raw = readfile(RUN_STATE);
	if (raw) {
		try {
			let parsed = json(raw);
			if (type(parsed) === 'object') {
				runtime = parsed;
			}
		} catch (e) {
			/* Keep default disconnected state if file is incomplete. */
		}
	}

	let fw_rc = system([ '/usr/libexec/proxy-workbench-vpn/firewall.sh', 'status' ]);
	let sb_ok = system([ '/bin/sh', '-c', 'command -v sing-box >/dev/null 2>&1' ]) === 0;
	let mh_ok = system([ '/bin/sh', '-c', 'command -v mihomo >/dev/null 2>&1' ]) === 0;

	return {
		enabled: enabled,
		country: country,
		kill_switch: kill_switch,
		core_pref: core_pref,
		firewall: fw_rc === 0 ? 'active' : 'inactive',
		cores: {
			'sing-box': sb_ok,
			'mihomo': mh_ok
		},
		runtime: runtime
	};
}

const methods = {
	status: {
		call: function() {
			return load_status();
		}
	},

	countries: {
		call: function() {
			let fallback = [ 'auto', 'AT', 'CH', 'DE', 'ES', 'FI', 'FR', 'GB', 'JP', 'NL', 'PL', 'RO', 'SE', 'SG', 'US' ];
			let raw = readfile('/tmp/proxy-workbench-vpn/countries.json');
			if (raw) {
				try {
					let arr = json(raw);
					if (type(arr) === 'array' && length(arr) > 0) {
						return { countries: arr };
					}
				} catch (e) {
					/* Fall back to default country list. */
				}
			}
			return { countries: fallback };
		}
	},

	set_options: {
		args: {
			country: 'country',
			kill_switch: true,
			core: 'core'
		},
		call: function(req) {
			let args = req.args || {};
			let u = cursor();
			u.load('proxy_workbench_vpn');
			if (exists(args, 'country')) {
				if (!valid_country(args.country)) {
					return { ok: false, error: 'invalid_country' };
				}
				u.set('proxy_workbench_vpn', 'main', 'country', args.country);
			}
			if (exists(args, 'kill_switch')) {
				u.set('proxy_workbench_vpn', 'main', 'kill_switch', args.kill_switch ? '1' : '0');
			}
			if (exists(args, 'core')) {
				if (!valid_core(args.core)) {
					return { ok: false, error: 'invalid_core' };
				}
				u.set('proxy_workbench_vpn', 'main', 'core', args.core);
			}
			u.commit('proxy_workbench_vpn');
			return { ok: true, status: load_status() };
		}
	},

	connect: {
		args: {
			country: 'country',
			kill_switch: true,
			core: 'core'
		},
		call: function(req) {
			let args = req.args || {};
			let u = cursor();
			u.load('proxy_workbench_vpn');
			if (exists(args, 'country')) {
				if (!valid_country(args.country)) {
					return { ok: false, error: 'invalid_country' };
				}
				u.set('proxy_workbench_vpn', 'main', 'country', args.country);
			}
			if (exists(args, 'kill_switch')) {
				u.set('proxy_workbench_vpn', 'main', 'kill_switch', args.kill_switch ? '1' : '0');
			}
			if (exists(args, 'core')) {
				if (!valid_core(args.core)) {
					return { ok: false, error: 'invalid_core' };
				}
				u.set('proxy_workbench_vpn', 'main', 'core', args.core);
			}
			u.commit('proxy_workbench_vpn');
			let ok = read_json_output([ CTRL, 'connect' ]);
			return { ok: !!ok, status: load_status() };
		}
	},

	disconnect: {
		call: function() {
			let ok = read_json_output([ CTRL, 'disconnect' ]);
			return { ok: !!ok, status: load_status() };
		}
	}
};

return { 'luci.proxy_workbench': methods };

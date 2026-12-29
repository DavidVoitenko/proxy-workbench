'use strict';

import { popen, readfile } from 'fs';
import { cursor } from 'uci';

const CTRL = '/usr/bin/proxy-workbench-vpn';

function valid_country(val) {
	return type(val) === 'string' && match(val, /^(auto|[A-Z]{2})$/) !== null;
}

function valid_core(val) {
	return val === 'auto' || val === 'sing-box' || val === 'mihomo';
}

// The controller answers for the page and for the command line, so both say the same.
function load_status() {
	let pipe = popen('/usr/bin/proxy-workbench-vpn status 2>/dev/null', 'r');
	let raw = pipe ? pipe.read('all') : null;
	if (pipe) {
		pipe.close();
	}
	try {
		let parsed = json(raw);
		if (type(parsed) === 'object') {
			return parsed;
		}
	} catch (e) {
		/* Without an answer the page must not claim a VPN. */
	}
	return {
		enabled: false,
		country: 'auto',
		kill_switch: true,
		core_pref: 'auto',
		firewall: 'inactive',
		cores: { 'sing-box': false, 'mihomo': false },
		runtime: { state: 'disconnected', error: '', country: 'auto' }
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
			// The search for a server takes longer than the page waits for an answer.
			let ok = system([ CTRL, 'connect', '--background' ]) === 0;
			return { ok: ok, status: load_status() };
		}
	},

	disconnect: {
		call: function() {
			let ok = system([ CTRL, 'disconnect' ]) === 0;
			return { ok: ok, status: load_status() };
		}
	}
};

return { 'luci.proxy_workbench': methods };

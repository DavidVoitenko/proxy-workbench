'use strict';

import { popen } from 'fs';
import { cursor } from 'uci';

const CTRL = '/usr/bin/proxy-workbench-vpn';

function valid_country(val) {
	return type(val) === 'string' && match(val, /^(auto|[A-Z]{2})$/) !== null;
}

function valid_core(val) {
	return val === 'auto' || val === 'sing-box' || val === 'mihomo';
}

function valid_mac(val) {
	return type(val) === 'string' && match(val, /^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$/) !== null;
}

// The controller answers for the page and for the command line, so both say the same. The command is always a text from
// this file: nothing that comes from the page may stand in it.
function answer(command, kind) {
	let pipe = popen(command, 'r');
	let raw = pipe ? pipe.read('all') : null;
	if (pipe) {
		pipe.close();
	}
	try {
		let parsed = json(raw);
		if (type(parsed) === kind) {
			return parsed;
		}
	} catch (e) {
		/* Without an answer the page must not claim anything. */
	}
	return null;
}

function load_status() {
	return answer('/usr/bin/proxy-workbench-vpn status 2>/dev/null', 'object') || {
		enabled: false,
		country: 'auto',
		kill_switch: true,
		core_pref: 'auto',
		firewall: 'inactive',
		cores: { 'sing-box': false, 'mihomo': false },
		runtime: { state: 'disconnected', error: '', country: 'auto' },
		own: { saved: false, public_after: false, about: null, check: null },
		ports: { open: false, count: 0 }
	};
}

function load_devices() {
	return answer('/usr/bin/proxy-workbench-vpn devices 2>/dev/null', 'array') || [];
}

const methods = {
	status: {
		call: function() {
			return load_status();
		}
	},

	countries: {
		call: function() {
			return { countries: answer('/usr/bin/proxy-workbench-vpn countries 2>/dev/null', 'array') || [ 'auto' ] };
		}
	},

	devices: {
		call: function() {
			return { devices: load_devices() };
		}
	},

	set_options: {
		args: {
			country: 'country',
			kill_switch: true,
			core: 'core',
			public_after: false,
			open_ports: false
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
			if (exists(args, 'public_after')) {
				u.set('proxy_workbench_vpn', 'main', 'public_after', args.public_after ? '1' : '0');
			}
			if (exists(args, 'open_ports')) {
				u.set('proxy_workbench_vpn', 'main', 'open_ports', args.open_ports ? '1' : '0');
			}
			u.commit('proxy_workbench_vpn');
			if (exists(args, 'open_ports')) {
				system([ CTRL, 'renew' ]);
			}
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

	set_device: {
		args: {
			mac: 'mac',
			direct: true,
			name: 'name'
		},
		call: function(req) {
			let args = req.args || {};
			if (!valid_mac(args.mac)) {
				return { ok: false, error: 'invalid_mac' };
			}
			let name = type(args.name) === 'string' ? args.name : '';
			let ok = system([ CTRL, 'device', args.mac, args.direct ? 'direct' : 'vpn', name ]) === 0;
			return { ok: ok, devices: load_devices() };
		}
	},

	// The links go to the controller through its standard input. They are in no answer, no command line and no log.
	check_server: {
		args: {
			links: 'links'
		},
		call: function(req) {
			let links = (req.args || {}).links;
			if (type(links) !== 'string' || !length(links) || length(links) > 16384) {
				return { ok: false, error: 'link_unknown' };
			}
			let pipe = popen('/usr/bin/proxy-workbench-vpn server check --background >/dev/null 2>&1', 'w');
			if (!pipe) {
				return { ok: false, error: 'busy' };
			}
			pipe.write(links + '\n');
			let rc = pipe.close();
			// Without a result or with exit code 2 the controller was busy with the connection.
			let status = load_status();
			if (rc === 2 || rc === 512 || status?.own?.check == null) {
				return { ok: false, error: 'busy', status: status };
			}
			return { ok: true, status: status };
		}
	},

	use_server: {
		call: function() {
			let ok = system([ CTRL, 'server', 'use' ]) === 0;
			return { ok: ok, status: load_status() };
		}
	},

	forget_server: {
		call: function() {
			let ok = system([ CTRL, 'server', 'forget' ]) === 0;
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

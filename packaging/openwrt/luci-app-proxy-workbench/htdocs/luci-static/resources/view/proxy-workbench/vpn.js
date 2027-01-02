'use strict';
'require view';
'require rpc';
'require poll';
'require ui';

var callStatus = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'status',
	expect: {}
});

var callCountries = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'countries',
	expect: { countries: [ 'auto' ] }
});

var callConnect = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'connect',
	params: [ 'country', 'kill_switch', 'core' ],
	expect: {}
});

var callDisconnect = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'disconnect',
	expect: {}
});

var callSetOptions = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'set_options',
	params: [ 'country', 'kill_switch', 'core' ],
	expect: {}
});

var callSetMore = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'set_options',
	params: [ 'public_after', 'open_ports' ],
	expect: {}
});

var callDevices = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'devices',
	expect: { devices: [] }
});

var callSetDevice = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'set_device',
	params: [ 'mac', 'direct', 'name' ],
	expect: {}
});

var callCheckServer = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'check_server',
	params: [ 'links' ],
	expect: {}
});

var callUseServer = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'use_server',
	expect: {}
});

var callForgetServer = rpc.declare({
	object: 'luci.proxy_workbench',
	method: 'forget_server',
	expect: {}
});

function stateLabel(state) {
	switch (state) {
	case 'connected':
		return _('Connected');
	case 'connecting':
		return _('Connecting');
	case 'reconnecting':
		return _('Reconnecting');
	case 'error':
		return _('Error');
	default:
		return _('Disconnected');
	}
}

function errorLabel(code) {
	switch (code) {
	case 'core_missing':
		return _('Install sing-box or mihomo first.');
	case 'list_verify_failed':
		return _('Server list signature check failed.');
	case 'no_working_server':
		return _('No working server responded.');
	case 'firewall_failed':
		return _('Could not apply firewall protection.');
	case 'core_start_failed':
		return _('Could not start the VPN core.');
	case 'tunnel_down':
		return _('The VPN core stopped and is starting again.');
	case 'no_traffic':
		return _('No page opens through the VPN server.');
	case 'own_no_answer':
		return _('Your own server does not answer.');
	case 'link_unknown':
		return _('This is not a link of a VPN server. Such a link starts with vless://, trojan://, ss:// or hysteria2://.');
	case 'link_unsupported':
		return _('The VPN core of this router does not have this kind of connection.');
	case 'link_unsafe':
		return _('This link switches off the check of the certificate. Somebody on the way could read everything, so it is not used.');
	case 'link_home':
		return _('This address belongs to a home network, not to a server on the internet.');
	case 'memory_low':
		return _('The router has too little free memory for a check while the VPN is on. Disconnect and check again.');
	case 'busy':
		return _('The router is busy with the connection. Try again in a minute.');
	default:
		return code || _('None');
	}
}

// A VPN that looks for a server is on too: the protection may hold the traffic, so the button has to switch it off.
function isOn(st) {
	var state = (st && st.runtime) ? st.runtime.state : '';
	return !!(st && st.enabled) || state === 'connected' || state === 'connecting' || state === 'reconnecting';
}

function countryLabel(code) {
	if (code === 'auto')
		return _('Auto (fastest verified)');
	try {
		return new Intl.DisplayNames([ document.documentElement.lang || 'en' ], { type: 'region' }).of(code) + ' (' + code + ')';
	} catch (e) {
		return code;            // An old browser does not know the names of countries.
	}
}

// Many people write the country into the name of a server, as a flag or as two letters.
function countryFromName(name) {
	var flag = Array.from(name || '').map(function(sign) { return sign.codePointAt(0) - 0x1F1E6; });
	for (var i = 0; i + 1 < flag.length; i++) {
		if (flag[i] >= 0 && flag[i] < 26 && flag[i + 1] >= 0 && flag[i + 1] < 26)
			return String.fromCharCode(65 + flag[i], 65 + flag[i + 1]);
	}
	var letters = (name || '').match(/(?:^|[^A-Za-z0-9])([A-Z]{2})(?![A-Za-z0-9])/);
	return letters ? letters[1] : '';
}

function clear(node) {
	while (node.firstChild)
		node.removeChild(node.firstChild);
}

function row(cells) {
	return E('div', { 'class': 'tr' }, cells.map(function(cell) {
		return E('div', { 'class': 'td left' }, cell);
	}));
}

function field(title, content, hint) {
	return E('div', { 'class': 'cbi-value' }, [
		E('label', { 'class': 'cbi-value-title' }, title),
		E('div', { 'class': 'cbi-value-field' }, [].concat(content, hint ? [ E('div', { 'class': 'cbi-value-description' }, hint) ] : []))
	]);
}

return view.extend({
	busy: false,

	load: function() {
		return Promise.all([
			callStatus(),
			callCountries(),
			callDevices().catch(function() { return []; })
		]);
	},

	renderStateRows: function(container, st) {
		var rt = (st && st.runtime) ? st.runtime : {};
		var state = rt.state || 'disconnected';
		var coreActive = rt.core || st.core_pref || 'auto';
		var fwActive = (st && st.firewall === 'active') ? _('Active') : _('Inactive');
		var own = rt.source === 'own';
		var verified = own ? _('Not needed, this is your own server')
			: (rt.list_verified ? _('Verified signature') : _('Not checked'));
		var about = (st && st.own && st.own.about) ? st.own.about : {};
		var serverText = rt.server_label || rt.server_host || _('None');
		var hasCore = (st && st.cores && (st.cores['sing-box'] || st.cores.mihomo));

		clear(container);

		var rows = [
			[ _('Status'), stateLabel(state) ],
			[ _('Country'), own ? (about.country ? countryLabel(about.country) : _('Not known')) : countryLabel(rt.country || (st && st.country) || 'auto') ],
			[ _('Server'), serverText ],
			[ _('Core'), coreActive === 'auto' ? _('Auto') : coreActive ],
			[ _('Drop protection'), fwActive ],
			[ _('Server list'), verified ]
		];

		if (rt.error)
			rows.push([ _('Last error'), errorLabel(rt.error) ]);
		if (!hasCore)
			rows.push([ _('Warning'), _('Install sing-box or mihomo first.') ]);

		rows.forEach(function(pair) {
			container.appendChild(E('div', { 'class': 'tr' }, [
				E('div', { 'class': 'td left', 'style': 'width: 35%; font-weight: bold;' }, pair[0]),
				E('div', { 'class': 'td left' }, pair[1])
			]));
		});
	},

	updateView: function(st) {
		var connected = isOn(st);

		if (this.statusTable)
			this.renderStateRows(this.statusTable, st);

		if (this.mainBtn) {
			this.mainBtn.disabled = this.busy;
			this.mainBtn.textContent = connected ? _('Disconnect') : _('Connect');
			this.mainBtn.className = connected
				? 'btn cbi-button cbi-button-negative'
				: 'btn cbi-button cbi-button-action';
		}

		if (this.ownBox)
			this.updateOwn(st);
		if (this.portsCheck && !this.busy) {
			var ports = (st && st.ports) || {};
			this.portsCheck.checked = !!ports.open;
			this.portsCount.textContent = ports.count
				? _('Opened in the firewall settings: %d.').format(ports.count)
				: _('There are no opened ports in the firewall settings.');
		}

		if (this.countrySelect && !this.busy)
			this.countrySelect.value = (st && st.country) ? st.country : 'auto';
		if (this.killCheck && !this.busy)
			this.killCheck.checked = (st && st.kill_switch !== false);
		if (this.coreSelect && !this.busy)
			this.coreSelect.value = (st && st.core_pref) ? st.core_pref : 'auto';
	},

	// --- the own server

	// "Answers" is only true for the check of this moment, so a stored server shows its kind instead.
	serverRows: function(result, now) {
		return (result.servers || []).map(function(one, at) {
			var country = (result.answers === at + 1 && result.country) || countryFromName(one.name);
			return row([
				one.name || _('Without a name'),
				country ? countryLabel(country) : _('Country not known'),
				one.address || '',
				one.error ? errorLabel(one.error) : (now && result.answers === at + 1 ? _('Answers') : one.type)
			]);
		});
	},

	updateOwn: function(st) {
		var own = (st && st.own) || {};
		var check = own.check;
		var on = isOn(st);
		var self = this;
		var seen = JSON.stringify([ own, on ]);

		this.publicCheck.checked = !!own.public_after;
		if (seen === this.ownSeen)
			return;
		this.ownSeen = seen;

		clear(this.ownBox);
		this.ownRest.style.display = own.saved ? '' : 'none';
		this.countryHint.style.display = own.saved ? '' : 'none';
		if (own.saved) {
			this.ownBox.appendChild(E('div', { 'class': 'table cbi-section-table' }, this.serverRows(own.about || {})));
			this.forgetBtn.disabled = on;
			this.forgetHint.style.display = on ? '' : 'none';
		}

		clear(this.checkBox);
		if (!check)
			return;
		this.checkBox.appendChild(E('div', { 'class': 'table cbi-section-table' }, this.serverRows(check, true)));
		if (check.state === 'checking')
			this.checkBox.appendChild(E('p', { 'class': 'spinning' }, _('Checking whether the server answers. This takes up to half a minute.')));
		else if (check.state === 'works')
			this.checkBox.appendChild(E('p', {}, [
				_('The server answers and pages open through it.'), ' ',
				E('button', {
					'type': 'button',
					'class': 'btn cbi-button cbi-button-action',
					'click': function() {
						return self.act(callUseServer()).then(function(done) {
							if (done)
								self.linkInput.value = '';
						});
					}
				}, _('Use this server'))
			]));
		else if (check.error && !(check.servers || []).some(function(one) { return one.error === check.error; }))
			this.checkBox.appendChild(E('p', {}, errorLabel(check.error)));

		if (check.state === 'checking' && !this.waiting) {
			this.waiting = true;
			window.setTimeout(function() {
				self.waiting = false;
				self.ownSeen = null;
				callStatus().then(function(s) { self.updateView(s); }).catch(function() {});
			}, 2000);
		}
	},

	// Runs one request of a button and shows what has changed.
	act: function(request) {
		var self = this;
		return request.then(function(res) {
			if (res && res.status)
				self.updateView(res.status);
			if (res && res.ok)
				return true;
			ui.addNotification(null, E('p', errorLabel((res && res.error) || 'busy')));
			return false;
		}).catch(function(err) {
			ui.addNotification(null, E('p', _('Action failed: %s').format(err.message || err)));
			return false;
		});
	},

	renderOwn: function() {
		var self = this;

		this.linkInput = E('textarea', {
			'class': 'cbi-input-textarea',
			'rows': 3,
			'style': 'width: 100%;',
			'spellcheck': 'false',
			'autocomplete': 'off',
			'placeholder': 'vless://'
		});
		this.ownBox = E('div');
		this.checkBox = E('div', { 'aria-live': 'polite' });
		this.publicCheck = E('input', {
			'type': 'checkbox',
			'class': 'cbi-input-checkbox',
			'change': function() { return self.act(callSetMore(self.publicCheck.checked, undefined)); }
		});
		this.forgetBtn = E('button', {
			'type': 'button',
			'class': 'btn cbi-button cbi-button-negative',
			'click': function() { return self.act(callForgetServer()); }
		}, _('Forget this server'));
		this.forgetHint = E('span', {}, [ ' ', _('Disconnect the VPN first.') ]);
		this.ownRest = E('div', {}, [
			field(_('If it does not answer'), [ this.publicCheck, ' ', _('Use free public servers') ],
				_('Without this the router waits until your server is back. With it a free server stands in, and the router returns to yours as soon as it answers.')),
			field('', [ this.forgetBtn, this.forgetHint ])
		]);

		return E('div', { 'class': 'cbi-section' }, [
			E('h3', {}, _('Your own server')),
			E('div', { 'class': 'cbi-section-descr' },
				_('Paste the link of your VPN server, and the router uses it instead of the free ones. Several links of one server may be pasted together. They are stored on the router, where only its administrator can read them, and are never shown again.')),
			this.ownBox,
			this.ownRest,
			field(_('Link'), this.linkInput),
			field('', E('button', {
				'type': 'button',
				'class': 'btn cbi-button cbi-button-neutral',
				'click': function() {
					self.ownSeen = null;
					return self.act(callCheckServer(self.linkInput.value));
				}
			}, _('Check'))),
			this.checkBox
		]);
	},

	// --- the devices at home

	updateDevices: function(devices) {
		var self = this;
		var seen = JSON.stringify(devices);

		// A list that is just open under the finger must not jump away.
		if (seen === this.devicesSeen || this.devicesBox.contains(document.activeElement))
			return;
		this.devicesSeen = seen;
		clear(this.devicesBox);
		this.directHint.style.display = devices.some(function(one) { return one.direct; }) ? '' : 'none';
		if (!devices.length) {
			this.devicesBox.appendChild(E('p', {}, _('No devices found yet. Connect one to this router and wait a moment.')));
			return;
		}
		devices.slice().sort(function(a, b) {
			return (b.direct - a.direct) || (b.home - a.home) || (!a.name - !b.name) || a.name.localeCompare(b.name) || (a.mac < b.mac ? -1 : 1);
		}).forEach(function(one) {
			var name = one.name || _('Without a name');
			var choice = E('select', {
				'class': 'cbi-input-select',
				'style': 'width: 10em; min-width: 10em;',
				'aria-label': name,
				'change': function() {
					choice.disabled = true;
					callSetDevice(one.mac, choice.value === 'direct', one.name).then(function(res) {
						choice.blur();
						self.devicesSeen = null;
						self.updateDevices((res && res.devices) || devices);
						if (!res || !res.ok)
							ui.addNotification(null, E('p', errorLabel('busy')));
					}).catch(function(err) {
						choice.disabled = false;
						ui.addNotification(null, E('p', _('Action failed: %s').format(err.message || err)));
					});
				}
			}, [
				E('option', { 'value': 'vpn', 'selected': one.direct ? null : '' }, _('Through the VPN')),
				E('option', { 'value': 'direct', 'selected': one.direct ? '' : null }, _('Directly'))
			]);
			self.devicesBox.appendChild(row([
				[ name, E('br'), E('small', {}, one.mac) ],
				one.home ? one.address : _('Not at home now'),
				choice
			]));
		});
	},

	renderDevices: function() {
		this.devicesBox = E('div', { 'class': 'table cbi-section-table' });
		this.directHint = E('p', {}, E('strong', {},
			_('Devices that go directly are outside the VPN, also when it breaks: sites see your home address, and your provider sees which sites they open.')));
		return E('div', { 'class': 'cbi-section' }, [
			E('h3', {}, _('Devices at home')),
			E('div', { 'class': 'cbi-section-descr' },
				_('While the VPN is on, every device goes through it. Choose “Directly” for a device that must not, for example a TV with channels of your country. The choice belongs to the network card of the device. A phone that changes its Wi-Fi address goes through the VPN again.')),
			this.devicesBox,
			this.directHint
		]);
	},

	// --- the opened ports

	renderPorts: function() {
		var self = this;

		this.portsCount = E('span');
		this.portsCheck = E('input', {
			'type': 'checkbox',
			'class': 'cbi-input-checkbox',
			'change': function() { return self.act(callSetMore(undefined, self.portsCheck.checked)); }
		});
		return E('div', { 'class': 'cbi-section' }, [
			E('h3', {}, _('Ports opened on this router')),
			E('div', { 'class': 'cbi-section-descr' }, [
				_('If you have opened a port, for example for a camera or a game server, nobody reaches it from outside while the VPN is on: the answers go into the VPN.'), ' ',
				this.portsCount
			]),
			field(_('Opened ports'), [ this.portsCheck, ' ', _('Answer from outside while the VPN is on') ],
				_('Whoever connects sees your home address, the same as without a VPN. Only the answers to such connections go around the VPN.'))
		]);
	},

	render: function(data) {
		var self = this;
		var st = data[0] || {};
		var countries = Array.isArray(data[1]) ? data[1] : [ 'auto' ];
		var connected = isOn(st);

		this.statusTable = E('div', { 'class': 'table cbi-section-table' });
		this.renderStateRows(this.statusTable, st);

		this.countrySelect = E('select', { 'class': 'cbi-input-select' },
			countries.map(function(cc) {
				return E('option', {
					'value': cc,
					'selected': (cc === (st.country || 'auto')) ? '' : null
				}, countryLabel(cc));
			})
		);

		this.killCheck = E('input', {
			'type': 'checkbox',
			'class': 'cbi-input-checkbox',
			'checked': (st.kill_switch !== false) ? '' : null
		});

		this.coreSelect = E('select', { 'class': 'cbi-input-select' }, [
			E('option', { 'value': 'auto', 'selected': ((st.core_pref || 'auto') === 'auto') ? '' : null }, _('Auto')),
			E('option', { 'value': 'sing-box', 'selected': (st.core_pref === 'sing-box') ? '' : null }, 'sing-box'),
			E('option', { 'value': 'mihomo', 'selected': (st.core_pref === 'mihomo') ? '' : null }, 'mihomo')
		]);

		this.countrySelect.addEventListener('change', function() {
			callSetOptions(self.countrySelect.value, self.killCheck.checked, self.coreSelect.value).then(function(res) {
				if (res && res.status)
					self.updateView(res.status);
			});
		});

		this.killCheck.addEventListener('change', function() {
			callSetOptions(self.countrySelect.value, self.killCheck.checked, self.coreSelect.value).then(function(res) {
				if (res && res.status)
					self.updateView(res.status);
			});
		});

		this.coreSelect.addEventListener('change', function() {
			callSetOptions(self.countrySelect.value, self.killCheck.checked, self.coreSelect.value).then(function(res) {
				if (res && res.status)
					self.updateView(res.status);
			});
		});

		this.mainBtn = E('button', {
			'type': 'button',
			'class': connected ? 'btn cbi-button cbi-button-negative' : 'btn cbi-button cbi-button-action',
			'style': 'min-width: 180px; font-size: 1.05em; padding: 8px 18px;',
			'click': function() {
				if (self.busy)
					return;
				self.busy = true;
				self.mainBtn.disabled = true;
				callStatus().then(function(cur) {
					if (isOn(cur)) {
						return callDisconnect();
					}
					return callConnect(self.countrySelect.value, self.killCheck.checked, self.coreSelect.value);
				}).then(function(res) {
					self.busy = false;
					if (res && res.status)
						self.updateView(res.status);
					else
						return callStatus().then(function(s) { self.updateView(s); });
				}).catch(function(err) {
					self.busy = false;
					self.mainBtn.disabled = false;
					ui.addNotification(null, E('p', _('Action failed: %s').format(err.message || err)));
				});
			}
		}, connected ? _('Disconnect') : _('Connect'));

		poll.add(function() {
			if (self.busy)
				return Promise.resolve();
			return Promise.all([ callStatus(), callDevices() ]).then(function(now) {
				self.updateView(now[0]);
				self.updateDevices(now[1]);
			});
		}, 5);

		this.countryHint = E('div', { 'class': 'cbi-value-description' }, _('The country is for the free servers. Your own server stays where it is.'));

		var page = E('div', { 'class': 'cbi-map' }, [
			E('h2', {}, 'Proxy Workbench VPN'),
			E('div', { 'class': 'cbi-map-descr' },
				_('One-button VPN using verified server lists. Traffic stops if the tunnel drops while protection is on.')),
			E('div', { 'class': 'cbi-section' }, [
				this.statusTable
			]),
			E('div', { 'class': 'cbi-section' }, [
				E('div', { 'class': 'cbi-value' }, [
					E('label', { 'class': 'cbi-value-title' }, _('Country')),
					E('div', { 'class': 'cbi-value-field' }, [ this.countrySelect, this.countryHint ])
				]),
				E('div', { 'class': 'cbi-value' }, [
					E('label', { 'class': 'cbi-value-title' }, _('Drop protection')),
					E('div', { 'class': 'cbi-value-field' }, [
						this.killCheck,
						' ',
						_('Block traffic if the VPN drops')
					])
				]),
				E('div', { 'class': 'cbi-value' }, [
					E('label', { 'class': 'cbi-value-title' }, _('Core')),
					E('div', { 'class': 'cbi-value-field' }, this.coreSelect)
				]),
				E('div', { 'class': 'cbi-page-actions' }, [
					this.mainBtn
				])
			]),
			this.renderOwn(),
			this.renderDevices(),
			this.renderPorts()
		]);
		this.updateView(st);
		this.updateDevices(Array.isArray(data[2]) ? data[2] : []);
		return page;
	},

	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});

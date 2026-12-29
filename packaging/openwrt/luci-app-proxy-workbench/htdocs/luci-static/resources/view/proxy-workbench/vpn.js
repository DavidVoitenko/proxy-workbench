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
	return code;
}

return view.extend({
	busy: false,

	load: function() {
		return Promise.all([
			callStatus(),
			callCountries()
		]);
	},

	renderStateRows: function(container, st) {
		var rt = (st && st.runtime) ? st.runtime : {};
		var state = rt.state || 'disconnected';
		var coreActive = rt.core || st.core_pref || 'auto';
		var fwActive = (st && st.firewall === 'active') ? _('Active') : _('Inactive');
		var verified = rt.list_verified ? _('Verified signature') : _('Not checked');
		var serverText = rt.server_label || rt.server_host || _('None');
		var hasCore = (st && st.cores && (st.cores['sing-box'] || st.cores.mihomo));

		while (container.firstChild)
			container.removeChild(container.firstChild);

		var rows = [
			[ _('Status'), stateLabel(state) ],
			[ _('Country'), countryLabel(rt.country || (st && st.country) || 'auto') ],
			[ _('Server'), serverText ],
			[ _('Core'), coreActive ],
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

		if (this.countrySelect && !this.busy)
			this.countrySelect.value = (st && st.country) ? st.country : 'auto';
		if (this.killCheck && !this.busy)
			this.killCheck.checked = (st && st.kill_switch !== false);
		if (this.coreSelect && !this.busy)
			this.coreSelect.value = (st && st.core_pref) ? st.core_pref : 'auto';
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
			return callStatus().then(function(s) {
				self.updateView(s);
			});
		}, 5);

		return E('div', { 'class': 'cbi-map' }, [
			E('h2', {}, 'Proxy Workbench VPN'),
			E('div', { 'class': 'cbi-map-descr' },
				_('One-button VPN using verified server lists. Traffic stops if the tunnel drops while protection is on.')),
			E('div', { 'class': 'cbi-section' }, [
				this.statusTable
			]),
			E('div', { 'class': 'cbi-section' }, [
				E('div', { 'class': 'cbi-value' }, [
					E('label', { 'class': 'cbi-value-title' }, _('Country')),
					E('div', { 'class': 'cbi-value-field' }, this.countrySelect)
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
			])
		]);
	},

	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});

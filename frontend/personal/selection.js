      function matches(item) {
        if (!profile) {
          if (!comparison) return true;
          const site = latestObservation(item);
          return site?.reference_status === comparison &&
            (comparison !== 'matched' || (site.status === 'passed' && item.status === 'passed'));
        }
        const site = siteFor(item);
        return !!site && (comparison === 'changed' || site.status === 'passed') &&
          (!(targetIPv6 || profileExitIPv6) || matchesIPv6(site, targetIPv6, profileExitIPv6, ipv6Window)) &&
          (!comparison || site.reference_status === comparison);
      }
      // A mutation may return a regular list. Never apply the previous
      // inventory's metadata to a replacement or silently widen a selection.
      if (networks && !data.network_inventory) {
        area.replaceChildren();
        selected.clear();
        clearTimeout(timer);
        timer = setTimeout(refresh, 0);
        return;
      }
      const providers = [...new Set(data.items.map(item => item.provider).filter(Boolean))]
        .sort((a, b) => a.localeCompare(b, lang));
      if (!providers.includes(providerFilter)) providerFilter = '';
      const matchesStatus = item => {
        if (statusFilter === 'passed') return item.status === 'passed';
        if (statusFilter === 'errors') return item.status !== 'passed' && item.status !== 'unchecked';
        if (statusFilter === 'unchecked') return item.status === 'unchecked';
        if (statusFilter === 'expiring') return item.expiring;
        return true;
      };
      const candidates = data.items.filter(item => (!providerFilter || item.provider === providerFilter) &&
        matchesStatus(item) && (!onlyStable || item.history?.stable) &&
        (!family || item.history?.exit_family === family) && matches(item));
      const perSubnet = new Map();
      const items = !subnetCap ? candidates : candidates.filter(item => {
        const prefix = item.network?.prefix;
        if (!prefix) return false;
        const count = perSubnet.get(prefix) || 0;
        if (count >= subnetCap) return false;
        perSubnet.set(prefix, count + 1);
        return true;
      });
      const ids = items.map(item => item.id);
      const visibleIds = new Set(ids);
      const activeId = data.listener?.id;
      const checkable = items.filter(item => item.id !== activeId && item.id !== data.listener?.via_exit_id && !['expired', 'delete_pending'].includes(item.status)).map(item => item.id);
      if (exits) {
        const members = new Map(exits.map(row => [row.id, row]));
        const matched = data.items.filter(row => members.has(row.id));
        const eligible = new Set(checkable);
        if (matched.length !== members.size || new Set(matched.map(row => row.id)).size !== members.size ||
            matched.some(row => !eligible.has(row.id) || row.status === 'unavailable' ||
              row.storage !== members.get(row.id).storage || row.revision !== members.get(row.id).revision)) {
          status.textContent = uiLabel('vpn.exitsChanged');
          return;
        }
        for (const id of members.keys()) selected.add(id);
        status.textContent = scheduleScope ? uiLabel('vpn.watchSetup') : uiLabel('vpn.exitsSelected', {count:members.size});
      }
      if (failed?.length) {
        selected.clear();
        for (const id of failed) selected.add(id);
        status.textContent = (uiLabel('personal.couldNotApplyChangesTo') + ' ') + failed.length;
      } else if (changed) {
        status.textContent = (uiLabel('personal.passwordsChanged') + ' ') + changed.length;
      }
      for (const id of selected) if (!visibleIds.has(id)) selected.delete(id);
      area.replaceChildren(node('div', 'imp-counters',
        counter(uiLabel('personal.total'), summary.total), counter(uiLabel('personal.working2'), summary.passed),
        counter(uiLabel('personal.errors'), summary.errors),
        counter(uiLabel('personal.expiringIn3Days'), summary.expiring)));
      const filters = node('div', 'button-row');
      const byStatus = node('select');
      for (const [value, title] of [
        ['all', 'ownDesk.allStates'], ['passed', 'personal.working2'], ['errors', 'personal.errors'],
        ['unchecked', 'personal.unchecked'], ['expiring', 'personal.expiringIn3Days']
      ]) byStatus.add(new Option(uiLabel(title), value));
      byStatus.value = statusFilter;
      byStatus.addEventListener('change', () => {
        statusFilter = byStatus.value;
        selected.clear();
        render(data);
      });
      filters.append(label(uiLabel('ownDesk.lastState'), byStatus));
      if (providers.length) {
        const byProvider = node('select');
        byProvider.add(new Option(uiLabel('ownDesk.allProviders'), ''));
        for (const name of providers) byProvider.add(new Option(name, name));
        byProvider.value = providerFilter;
        byProvider.addEventListener('change', () => {
          providerFilter = byProvider.value;
          selected.clear();
          render(data);
        });
        filters.append(label(providerTitle(), byProvider));
      }
      if (summary.expiring) {
        const due = button(uiLabel('ownDesk.due', {count:summary.expiring}), () => {
          statusFilter = 'expiring';
          profile = comparison = providerFilter = '';
          onlyStable = false;
          family = null;
          targetIPv6 = profileExitIPv6 = false;
          ipv6Window = 'last_7d';
          subnetCap = 0;
          selected.clear();
          render(data);
        });
        filters.append(due);
      }
      if (document.getElementById('renewal-panel')) {
        filters.append(button(uiLabel('renewDesk.review'),
          () => document.dispatchEvent(new Event('pwb:renewal-review'))));
      }
      const stable = button(uiLabel('personal.stableOnly'), () => {
        onlyStable = !onlyStable;
        selected.clear();
        render(data);
      }, onlyStable ? 'primary' : 'light');
      stable.setAttribute('aria-pressed', String(onlyStable));
      stable.title = uiLabel('personal.stableHint');
      stable.disabled = Boolean(running);
      filters.append(stable);
      const networkButton = button(uiLabel('personal.subnets'), () => {
        if (networks) {
          networks = false;
          subnetCap = 0;
          selected.clear();
          render(data);
          return;
        }
        run(() => post('network-inventory', {}), latest => {
          if (!latest.network_inventory) throw new Error();
          networks = true;
          selected.clear();
          render(latest);
        });
      }, networks ? 'primary' : 'light');
      networkButton.disabled = Boolean(running);
      networkButton.setAttribute('aria-pressed', String(networks));
      filters.append(networkButton);
      if (networks) {
        const limit = input('number');
        limit.min = '0';
        limit.max = '10000';
        limit.step = '1';
        limit.required = true;
        limit.value = String(subnetCap);
        const apply = button(t('viewEdit.apply'), () => {
          if (!limit.reportValidity()) return;
          subnetCap = limit.valueAsNumber;
          selected.clear();
          render(data);
        });
        limit.addEventListener('keydown', event => {
          if (event.key === 'Enter') { event.preventDefault(); apply.click(); }
        });
        filters.append(label(uiLabel('personal.subnetCap'), limit), apply);
      }
      if (family || data.items.some(row => row.history?.exit_family)) {
        for (const version of [4, 6]) {
          const toggle = button(uiLabel('personal.latestExitFamily', {version}), () => {
            family = family === version ? null : version;
            selected.clear();
            render(data);
          }, family === version ? 'primary' : 'light');
          toggle.setAttribute('aria-pressed', String(family === version));
          toggle.disabled = Boolean(running);
          filters.append(toggle);
        }
      }
      if (tasks.size || comparison) {
        const bySite = node('select');
        bySite.append(new Option(uiLabel('personal.allSites'), ''));
        if (compared.size) {
          bySite.append(new Option(uiLabel('integrityNow.honest'), ':matched'),
            new Option(uiLabel('integrityNow.changed'), ':changed'),
            new Option(uiLabel('integrityNow.skipped'), ':unverified'));
        }
        for (const [id, origin] of tasks) {
          const title = origin + ' · ' + id.slice(0,8);
          const passed = title + ' · ' + uiLabel(statuses.passed);
          bySite.append(new Option(compared.size ? passed : title, id));
          if (compared.has(id)) {
            bySite.append(new Option(passed + ' · ' + uiLabel(comparisons.matched), id + ':matched'),
              new Option(title + ' · ' + uiLabel(comparisons.changed), id + ':changed'));
          }
        }
        bySite.value = comparison ? profile + ':' + comparison : profile;
        bySite.disabled = Boolean(running);
        bySite.addEventListener('change', () => {
          [profile, comparison = ''] = bySite.value.split(':');
          targetIPv6 = profileExitIPv6 = false;
          ipv6Window = 'last_7d';
          selected.clear();
          render(data);
        });
        const v6 = button(uiLabel('personal.profileIPv6'), () => {
          targetIPv6 = !targetIPv6;
          selected.clear();
          render(data);
        }, targetIPv6 ? 'primary' : 'light');
        v6.setAttribute('aria-pressed', String(targetIPv6));
        v6.title = uiLabel(profile ? 'personal.ipv6Rules' : 'personal.profileIPv6Hint');
        v6.disabled = Boolean(running) || !profile;
        const exit6 = button(uiLabel('personal.profileIPv6Exit'), () => {
          profileExitIPv6 = !profileExitIPv6;
          selected.clear();
          render(data);
        }, profileExitIPv6 ? 'primary' : 'light');
        exit6.setAttribute('aria-pressed', String(profileExitIPv6));
        exit6.disabled = Boolean(running) || !profile;
        exit6.title = uiLabel('personal.ipv6Rules');
        filters.append(label(uiLabel(compared.size ? 'personal.referenceProfile' : 'personal.specificSite'), bySite), v6, exit6);
        if (targetIPv6 || profileExitIPv6) {
          const windowChoice = node('select');
          windowChoice.append(new Option(uiLabel('personal.ipv6LastWeek'), 'last_7d'),
            new Option(uiLabel('personal.ipv6LastDay'), 'last_24h'),
            new Option(uiLabel('personal.ipv6TwiceWeek'), 'two_7d'),
            new Option(uiLabel('personal.ipv6TwiceDay'), 'two_24h'));
          windowChoice.value = ipv6Window;
          windowChoice.disabled = Boolean(running);
          windowChoice.addEventListener('change', () => {
            ipv6Window = windowChoice.value;
            selected.clear();
            render(data);
          });
          filters.append(label(uiLabel('personal.ipv6Checks'), windowChoice));
        }
      }
      if (window.pwbCombinedQuota) filters.append(button(uiLabel('combinedQuota.title'), () =>
        openPanel((...args) => { clearQuota = window.pwbCombinedQuota(...args); })));
      area.append(filters);
      if (profile) area.append(hint(uiLabel(targetIPv6 || profileExitIPv6 ?
        'personal.ipv6Rules' : 'personal.profileIPv6Hint')));
      if (compared.size) area.append(hint(uiLabel('integrityNow.scope')));

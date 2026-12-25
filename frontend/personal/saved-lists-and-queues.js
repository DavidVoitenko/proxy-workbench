      // Keep the existing actions next to the summary, even when gateway
      // options, history and provider controls occupy multiple screens.
      const management = node('div', 'maint-block');
      if (items.length) area.append(management);
      let batchReview;
      const savedLists = node('div');
      function restoreSelection(selection) {
        profile = comparison = providerFilter = '';
        statusFilter = 'all';
        subnetCap = 0;
        family = null;
        onlyStable = targetIPv6 = profileExitIPv6 = false;
        selected.clear();
        for (const id of selection) selected.add(id);
        render(data);
      }
      function showLists() {
        batchReview?.reset();
        savedLists.replaceChildren();
        for (const {storage, token, count} of data.check_lists || []) {
          const title = storeName(storage) + ' · ' + uiLabel('personal.selected') + ' ' + count;
          const restore = button(selectionLabel('restore'), () => {
            if (!confirm(title + '\n' + selectionLabel('reset'))) return;
            run(() => post('check-selection', {action:'restore', storage, token}), result => {
              const rows = new Map(data.items.map(row => [row.id, row]));
              if (result.ids.length !== count || result.ids.some((id, i) => {
                const row = rows.get(id);
                return !row || row.storage !== storage || row.revision !== result.expected_accesses[i][1];
              })) {
                status.textContent = uiLabel('resumeOwn.stale');
                return;
              }
              restoreSelection(result.ids);
            });
          });
          const forget = button(selectionLabel('forget'), () => {
            if (!confirm(title + '\n' + selectionLabel('forget') + '?')) return;
            run(() => post('check-selection', {action:'forget', storage, token, confirm:true}), result => {
              data.check_lists = result.check_lists;
              showLists();
            });
          });
          savedLists.append(node('div', 'button-row', node('strong', '', title), restore, forget));
        }
      }
      if (!running) {
        showLists();
        area.append(savedLists);
      }
      if (networks) {
        area.append(hint(uiLabel('personal.subnetHint')));
        if (subnetCap) area.append(hint(uiLabel('personal.subnetShown', {shown:items.length, total:candidates.length})));
        if (candidates.some(item => item.network.shared)) area.append(hint(uiLabel('personal.subnetWarning')));
      }
      if (Array.isArray(data.profiles)) {
        const box = schedules(data, restoreSelection, store => {
          controls.storage.value = store;
          controls.box.open = true;
          target.scrollIntoView({block:'center'});
          target.focus({preventScroll:true});
        });
        area.append(box);
        if (scheduleScope) requestAnimationFrame(() => {
          if (!active() || !area.contains(box)) return;
          box.scrollIntoView({block:'start', inline:'nearest'});
          box.firstElementChild.focus({preventScroll:true});
        });
      }
      if (running) {
        status.textContent = uiLabel('personal.checkingProxies');
        nextProgress(1500);
      }
      if (progress?.total || progress?.skipped || progress?.reference_skipped) {
        area.append(counter(uiLabel('personal.lastCheck'), progress.checked + ' / ' + progress.total));
        if (progress.family_deadline) area.append(hint(uiLabel('family.deadline')));
        if (progress.family_stopped) area.append(hint(uiLabel('family.stopped')));
        if (progress.reference_matched) area.append(counter(uiLabel('personal.referenceMatched'), progress.reference_matched));
        if (progress.reference_changed) area.append(counter(uiLabel('personal.referenceChanged'), progress.reference_changed));
        if (progress.reference_skipped) area.append(counter(uiLabel('personal.referenceSkipped'), progress.reference_skipped));
        if (progress.reference_skipped && progress.error === 'target_unavailable' && !progress.proxy_pause)
          area.append(hint(uiLabel('integrityNow.deferred')));
        if (progress.skipped) area.append(counter(uiLabel('personal.skipCount'), progress.skipped));
        if (progress.gateway_wait_skipped) area.append(counter(uiLabel('personal.skippedQuota'), progress.gateway_wait_skipped));
        if (progress.expired_skipped) area.append(counter(uiLabel('personal.skippedExpiry'), progress.expired_skipped));
        if (progress.proxy_pause && progress.error === 'target_unavailable')
          area.append(hint(uiLabel('resumeOwn.proxyPause', {code:progress.proxy_pause})));
        else if (progress.target_pause && progress.error === 'target_unavailable')
          area.append(hint(progress.repeated_status === progress.target_pause ?
            uiLabel('resumeOwn.repeatedStatus', {code:progress.target_pause}) :
            uiLabel('resumeOwn.targetPause', {code:progress.target_pause})));
        else if (progress.error === 'network_down' && progress.local_resource) {
          const local = {handles:'personal.localHandles', address:'personal.localAddress', memory:'personal.localMemory'};
          area.append(hint(uiLabel(Object.hasOwn(local, progress.local_resource) ?
            local[progress.local_resource] : statuses.network_down)));
        } else if (Object.hasOwn(statuses, progress.error)) area.append(hint(uiLabel(statuses[progress.error])));
        else if (progress.family_run && progress.error === 'local_denied') area.append(hint(uiLabel('trial.denied')));
        else if (progress.family_run && Object.hasOwn(errors, progress.error))
          area.append(hint(uiLabel(errors[progress.error])));
      }
      if (data.listener?.device_revoked) {
        area.append(hint(uiLabel('personal.grantStopped')),
          button(uiLabel('personal.stopPrivateGateway'), () => run(() => post('disconnect', {}), render), 'danger'));
      } else if (data.listener?.udp || (data.listener && /^http:\/\/127\.0\.0\.1:\d{1,5}$/.test(data.listener.url))) {
        const udp = data.listener.udp;
        const url = data.listener.url;
        const queue = data.listener.provider_queue;
        const autoUsage = udp || data.listener.provider_budget || data.listener.blocklist_active ||
          data.listener.asset_cache || data.listener.device_metered;
        if (queue?.limit != null || data.listener.save_traffic || autoUsage) {
          const usage = node('div', 'imp-counters');
          const notice = hint('');
          notice.setAttribute('role', 'status');
          const replayBinding = data.listener.asset_replay?.binding;
          const replay = button(uiLabel('assetCache.replay'), async () => {
            if (!visible() || replay.disabled || !confirm(uiLabel('assetCache.replayConfirm'))) return;
            clearTimeout(usageTimer);
            const id = ++sequence;
            replay.disabled = update.disabled = true;
            try {
              const result = await api('/api/personal/asset-replay',
                {binding:replayBinding, confirm:true}, {timeoutMs:5000});
              if (!visible() || sequence !== id) return;
              if (result.listener?.asset_replay?.binding !== replayBinding) return refresh();
              showUsage(result.listener);
              if (!result.listener.asset_replay.active) notice.textContent = uiLabel('assetCache.notReady');
            } catch {
              if (visible() && id === sequence) {
                notice.textContent = uiLabel('allowance.failed');
                readUsage(true);
              }
            } finally {
              if (visible()) {
                update.disabled = Boolean(running);
                if (id === sequence && !running) usageTimer = setTimeout(() => readUsage(false), 2500);
              }
            }
          });
          const renewal = udp?.binding && data.items.find(row => row.id === activeId);
          let updateRenewal, renewalControls;
          if (renewal) {
            const extra = input('number'), message = hint(''), progress = hint('');
            progress.setAttribute('role', 'status');
            Object.assign(extra, {required:true, min:'1', step:'1', max:String(udp.extra_seconds),
              value:String(Math.min(120, udp.extra_seconds))});
            const caption = node('span'), form = node('div', 'button-row');
            let current = udp, pending = false;
            const extend = button(uiLabel('personalUdp.extend'), async () => {
              if (!visible() || area.inert || pending || extend.disabled || !extra.reportValidity() ||
                  current.expires_at * 1000 <= Date.now()) return;
              const seconds = Number(extra.value), target = current.target;
              if (!confirm(uiLabel('personalUdp.extendConfirm', {proxy:renewal.proxy, url, target, seconds}))) return;
              pending = extend.disabled = true;
              progress.textContent = uiLabel('personalUdp.extending');
              try {
                await post('extend-udp', {ids:[activeId], expected_accesses:[[renewal.storage, renewal.revision]],
                  binding:current.binding, confirm:true, confirm_udp:true, udp_target:target, seconds});
                progress.textContent = '';
              } catch {
                progress.textContent = uiLabel('personalUdp.extendFailed');
              } finally {
                pending = false;
                // Keep Stop available while the probe is in flight. An old reply
                // cannot restore a stopped or replaced listener.
                if (visible() && !area.inert) readUsage(true);
              }
            });
            form.append(node('label', '', caption, extra), extend);
            renewalControls = node('div', '', message, form, progress);
            updateRenewal = measured => {
              current = measured;
              const max = measured?.extra_seconds;
              form.hidden = !max;
              extra.max = String(max || 0);
              caption.textContent = max ? uiLabel('personalUdp.extra', {max}) : '';
              extend.disabled = Boolean(!max || pending || running || measured.renewing || measured.cooldown);
              message.textContent = !measured || pending ? '' : !max ? uiLabel('personalUdp.atLimit') :
                measured.renewing ? uiLabel('personalUdp.extending') :
                measured.cooldown ? uiLabel('personalUdp.cooldown', {seconds:measured.cooldown}) :
                uiLabel('personalUdp.repeat');
            };
          }
          function showUsage(listener) {
            const value = listener.provider_queue, cap = listener.provider_budget;
            usage.replaceChildren();
            if (udp) {
              const measured = listener.udp;
              if (measured.state === 'passed' && measured.source === 'probe' &&
                  measured.expires_at * 1000 > Date.now() && /^socks5:\/\/127\.0\.0\.1:\d{1,5}$/.test(url)) {
                usage.append(hint(uiLabel('personalUdp.passed', {
                  time:new Date(measured.measured_at * 1000).toLocaleString(lang),
                  target:measured.target, end:new Date(measured.expires_at * 1000).toLocaleTimeString(lang)
                })), node('code', '', url), counter(uiLabel('personalUdp.used'), measured.bytes));
                if (measured.limit_at) usage.append(hint(uiLabel('personalUdp.remaining', {
                  seconds:Math.ceil(measured.expires_at - Date.now()/1000),
                  end:new Date(measured.limit_at * 1000).toLocaleTimeString(lang)
                })));
                updateRenewal?.(measured);
                for (const budget of [listener.budget, listener.account_budget]) {
                  if (budget) usage.append(counter(uiLabel('allowance.remaining'), humanBytes(budget.remaining_bytes)));
                }
              } else {
                updateRenewal?.(null);
                usage.append(hint(uiLabel(measured.state === 'checking' ? 'personalUdp.pending' : 'personalUdp.stopped')));
              }
            }
            if (value?.limit != null) {
              usage.append(counter(uiLabel('personal.connectionLimit'), value.limit),
                counter(uiLabel('personal.connectedClients'), value.active),
                counter(uiLabel('personal.sharedChecks'), value.checks),
                counter(uiLabel('personal.waitingClients'), value.queued),
                counter(uiLabel('personal.clientTimeouts'), value.timed_out));
            }
            if (listener.blocklist_active) {
              usage.append(hint(uiLabel('blocklist.active')), counter(uiLabel('blocklist.blocked'), listener.blocklist_blocked));
            }
            if (listener.device_metered) {
              usage.append(hint(uiLabel('personal.grantActive')));
              if (listener.device_budget) usage.append(
                counter(uiLabel('allowance.remaining'), humanBytes(listener.device_budget.remaining_bytes)));
            }
            if (listener.asset_cache) {
              const cache = listener.asset_cache;
              usage.append(counter(uiLabel('assetCache.hits'), cache.hits),
                counter(uiLabel('assetCache.misses'), cache.misses),
                counter(uiLabel('assetCache.files'), cache.entries),
                counter(uiLabel('assetCache.bytes'), humanBytes(cache.bytes)));
              const mode = listener.asset_replay;
              replay.hidden = !mode || mode.active;
              replay.disabled = Boolean(running || !cache.entries || replay.hidden);
              if (mode?.active) usage.append(hint(uiLabel('assetCache.offline')),
                counter(uiLabel('assetCache.offlineMisses'), mode.misses));
            }
            if (listener.save_traffic) {
              usage.append(hint(uiLabel('media.active')), counter(uiLabel('media.hosts'), listener.media_domain_count),
                counter(uiLabel('media.count'), listener.media_blocked));
            }
            if (cap) {
              usage.append(hint(uiLabel('allowance.title')), counter(uiLabel('allowance.remaining'), humanBytes(cap.remaining_bytes)));
            }
            const message = (cap?.exhausted || listener.budget?.exhausted) ? uiLabel('personal.budgetExceeded') : '';
            if (notice.textContent !== message) notice.textContent = message;
          }
          showUsage(data.listener);
          // Read the active listener only. Avoid loading the account list and
          // its history on every tick, and discard replies after a restart.
          const visible = () => panel === area && area.contains(usage);
          let sequence = 0;
          async function readUsage(manual) {
            clearTimeout(usageTimer);
            const id = ++sequence;
            try {
              if (!visible() || (!manual && (document.hidden || area.inert))) return;
              const latest = await api('/api/personal/listener-status', {}, {timeoutMs:5000});
              if (!visible() || sequence !== id || area.inert) return;
              if (latest.listener?.id !== activeId || latest.listener.url !== url ||
                  latest.listener.udp?.state !== udp?.state || latest.listener.asset_replay?.binding !== replayBinding) {
                refresh();
                return;
              }
              if (latest.listener.device_revoked) {
                render({...data, listener:latest.listener});
                return;
              }
              showUsage(latest.listener);
            } catch {
              if (visible() && sequence === id) {
                if (udp) {
                  usage.replaceChildren();
                  updateRenewal?.(null);
                }
                notice.textContent = uiLabel('allowance.failed');
              }
            } finally {
              if (visible() && sequence === id && (!running || udp) && autoUsage)
                usageTimer = setTimeout(() => readUsage(false), 2500);
            }
          }
          const update = button(uiLabel('traffic.refresh'), () => readUsage(true));
          update.disabled = Boolean(running);
          area.append(usage, notice, update);
          if (renewalControls) area.append(renewalControls);
          if (replayBinding) area.append(replay);
          if ((!running || udp) && autoUsage) usageTimer = setTimeout(() => readUsage(false), 2500);
        } else if (data.listener.budget?.exhausted) area.append(hint(uiLabel('personal.budgetExceeded')));
        const copy = (title, text) => button(title, async () => {
          try {
            await navigator.clipboard.writeText(text);
            status.textContent = uiLabel('personal.copied');
          } catch { status.textContent = text; }
        });
        const stopGateway = button(uiLabel('personal.stopPrivateGateway'),
          () => run(() => post('disconnect', {}), render), 'danger');
        if (data.listener.password_required) {
          area.append(hint(uiLabel('privatePort.started')), node('code', '', url),
            hint(uiLabel('privatePort.forgotten')), stopGateway);
        } else if (udp) area.append(hint(uiLabel('personalUdp.client')), stopGateway);
        else area.append(hint(uiLabel('personal.privateGatewayRunningUntilStoppedOr')),
          node('div', 'button-row', node('code', '', url),
            copy('Chrome', '--proxy-server=' + url),
            copy('Playwright', 'proxy={"server": "' + url + '"}'),
            copy('PAC', 'function FindProxyForURL(url, host) { return "PROXY ' + url.slice(7) + '"; }'),
            stopGateway));
      }
      const savedQueues = node('div');
      function matchedProfiles(listing, plan) {
        return (plan?.matching_profiles || []).map(index => listing.profiles[index]);
      }
      function restoreProfile(plan, entry) {
        // Positions belong to a single listing. Recheck the plan and the
        // visible profile before touching the form, even after a vault lock.
        run(() => post(networks ? 'network-inventory' : 'list', {}), latest => {
          const current = latest.saved_checks.find(p => p.token === plan.token);
          const match = matchedProfiles(latest, current).find(p =>
            p.storage === entry.storage && p.id === entry.id && p.name === entry.name);
          if (!match || latest.running) {
            render(latest);
            status.textContent = uiLabel('resumeOwn.stale');
            return;
          }
          controls.box.open = true;
          controls.load(match);
          requestAnimationFrame(() => {
            if (active() && area.contains(target)) target.focus();
          });
        });
      }
      function savedControls(onContinue) {
        if (running) return;
        for (const plan of data.saved_checks || []) {
          const storage = plan.storage === 'file' ? fileTitle() : systemTitle();
          const summary = uiLabel('keepCheck.pending', {...plan, storage});
          const actions = node('div', 'button-row');
          const box = node('div', 'maint-block', node('strong', '', summary),
            hint(uiLabel('keepCheck.match')));
          if (plan.retry_at) {
            const time = new Date(plan.retry_at * 1000).toLocaleString(lang);
            box.append(hint(uiLabel('keepCheck.wait', {time})));
          }
          if (onContinue) for (const entry of matchedProfiles(data, plan)) {
            box.append(profileRow(entry, () => restoreProfile(plan, entry)));
          }
          if (onContinue) actions.append(button(uiLabel('keepCheck.resume'), () => {
            if (plan.retry_at && Date.now() < plan.retry_at * 1000) {
              status.textContent = uiLabel('keepCheck.wait', {
                time:new Date(plan.retry_at * 1000).toLocaleString(lang)});
              return;
            }
            if (window.confirm(summary + '\n' + uiLabel('keepCheck.confirmResume'))) onContinue(plan);
          }, 'primary'));
          actions.append(button(uiLabel('keepCheck.forget'), () => {
            if (!window.confirm(summary + '\n' + uiLabel('keepCheck.confirmForget'))) return;
            run(() => post('check-forget', {token:plan.token, confirm:true}), () => {
              data.saved_checks = data.saved_checks.filter(entry => entry.token !== plan.token);
              box.remove();
              status.textContent = uiLabel('keepCheck.forgotten');
            });
          }));
          box.append(actions);
          savedQueues.append(box);
        }
        if (savedQueues.childElementCount) area.append(savedQueues);
      }
      if (!items.length) {
        savedControls(null);
        if (!subnetCap || !candidates.length)
          area.append(hint(uiLabel(data.items.length ? 'personal.freshOnly' : 'personal.yourListIsEmpty')));
        return;
      }
      const udpHistory = [];
      const all = input('checkbox'), rows = node('tbody'), boxes = [];
      const head = node('tr', '', node('th', '', label(uiLabel('personal.all'), all)));
      for (const title of [uiLabel('personal.address'), providerTitle(), uiLabel('personal.latestExit'), uiLabel('personal.status'),
        uiLabel('personal.stability'), uiLabel('personal.latency'), uiLabel('personal.checked'), expiryTitle(),
        uiLabel('personal.gatewayUsageLimitMb'), noteTitle()]) {
        head.append(node('th', '', title));
      }
      if (networks) {
        head.append(node('th', '', uiLabel('live.cidr')), node('th', '', 'ASN'),
          node('th', '', uiLabel('personal.subnetRate')));
      }
      items.forEach((item, index) => {
        const box = input('checkbox');
        boxes.push(box);
        box.checked = selected.has(item.id);
        box.addEventListener('change', () => {
          if (box.checked) selected.add(item.id);
          else selected.delete(item.id);
          sync();
        });
        const row = node('tr', '', node('td', '', label(String(index + 1), box)));
        const canonical = /^(?:https?|socks5h?):\/\/(?:[a-z0-9.-]+|\[[a-f0-9:]+\]):\d+$/i.test(item.proxy);
        const address = node('td', 'mono', canonical ? item.proxy : '—', ' ', node('span', 'badge subtle', uiLabel('personal.mine')));
        if (item.auth) address.append(node('div', 'hint', '•••• · ',
          item.storage === 'file' ? fileTitle() : item.storage === 'session' ? sessionTitle() : systemTitle()));
        if (item.managed) address.append(node('div', 'hint', item.managed_by ? item.managed_by + ' · ' : '', uiLabel('personal.endpoint'), ' ', item.provider_country || '—'));
        if (item.id === activeId) address.append(data.listener.device_revoked
          ? node('span', 'badge warn', uiLabel('vpn.grant_revoked'))
          : node('span', 'badge pass', uiLabel('personal.gateway')));
        const site = profile ? siteFor(item) : null;
        const result = site || item;
        const current = item.status === 'expired' || item.status === 'delete_pending' ? item.status : result.status;
        const state = Object.hasOwn(statuses, current) ? current : 'unavailable';
        const badge = state === 'passed' ? 'pass' : state === 'unchecked' ? 'subtle' : 'fail';
        const date = result.checked_at ? new Date(result.checked_at * 1000).toLocaleString(lang) : '—';
        const delay = result.checked_at === item.checked_at && Number.isFinite(item.latency_ms)
          ? Math.round(item.latency_ms) + (' ' + uiLabel('personal.ms')) : '—';
        const verdict = node('td', '', node('span', 'badge ' + badge, uiLabel(statuses[state])));
        // The live panel tracks renewals. Historical dates never enable controls.
        if (item.udp_history_until * 1000 > Date.now() && !(item.id === activeId && data.listener?.udp)) {
          const notes = node('div', 'hint');
          for (const [stamp, key] of [[item.udp_refused_at, 'personalUdp.refused'],
                                     [item.udp_echo_at, 'personalUdp.lastEcho']]) {
            if (!Number.isFinite(stamp)) continue;
            const date = new Date(stamp * 1000);
            const time = node('time', '', date.toLocaleString(lang));
            time.dateTime = date.toISOString();
            notes.append(node('div', '', uiLabel(key), ' · ', time));
          }
          if (notes.childElementCount) {
            notes.append(uiLabel('personalUdp.scope'));
            verdict.append(notes);
            udpHistory.push({notes, until:item.udp_history_until * 1000});
          }
        }
        const observed = site || latestObservation(item);
        window.pwbPrivateAttempt?.(verdict, item, observed);
        if (observed?.reference_status === 'changed') {
          verdict.append(node('span', 'badge warn', uiLabel('integrityNow.changed')));
        }
        const certWarning = observed?.cert_warning || (!site && item.history?.cert_warning);
        if (certWarning === 'TLS_CERT_FORGED') {
          verdict.append(node('span', 'badge warn', uiLabel('failure.TLS_CERT_FORGED.title')));
        }
        const facts = observed && evidence(observed);
        if (facts) verdict.append(hint(observed.profile_id.slice(0,8) + ' · ' + facts));
        const expiry = node('td', '', item.expires || '—');
        if (item.expiring) expiry.append(node('span', 'badge warn', item.days_left === 0 ?
          uiLabel('renewDesk.today') : Number.isInteger(item.days_left) ?
            uiLabel('renewDesk.left', {days:item.days_left}) : uiLabel('personal.dueSoon')));
        const usage = node('td', '', ((item.traffic_bytes || 0) / 1000000).toLocaleString(lang,
          {maximumFractionDigits:3}) + ' / ' + String(item.limit_mb || '—'));
        if (item.reserved_bytes) usage.append(node('span', 'badge warn', uiLabel('personal.balanceHeld')));
        else if (item.over_limit) usage.append(node('span', 'badge warn', uiLabel('personal.limitReached')));
        if (item.history?.quarantined) address.append(node('div', 'badge warn', uiLabel('personal.quarantined')));
        const exit = [item.country, item.history?.exit_family && ('IPv' + item.history.exit_family)].filter(Boolean);
        const countryCell = node('td', '', exit.join(' · ') || '—');
        const geo = item.history?.country_evidence;
        if (geo && geo.status !== 'single') {
          const label = geo.status === 'confirmed' ? 'agreed' : geo.status === 'conflict' ? 'disputed' :
            geo.status === 'error' ? 'crosscheckUnavailable' : 'noConsensus';
          const code = value => typeof value === 'string' && /^[A-Z]{2}$/.test(value) ? value : '—';
          const pair = geo.status === 'confirmed' ? '' : ' · ' + code(geo.primary) + ' / ' + code(geo.secondary);
          countryCell.append(node('div', geo.status === 'confirmed' ? 'badge pass' : 'badge warn',
            uiLabel('purchase.' + label) + pair));
        }
        const quality = item.history?.exit_quality;
        if (quality && (!site || site.checked_at === item.checked_at)) {
          const type = ['mobile', 'hosting', 'residential', 'isp'].includes(quality.network)
            ? quality.network : 'unspecified';
          countryCell.append(node('div', 'hint', uiLabel('comparison.networkType') + ' · ' + uiLabel('comparison.' + type)));
          const listed = quality.denylist === 'listed';
          const verdict = listed ? 'trial.exitListed' : quality.denylist === 'not_listed'
            ? 'purchase.notListed' : 'comparison.unspecified';
          const badge = node('div', listed ? 'badge warn' : 'hint',
            (quality.denylist === 'unknown' ? uiLabel('purchase.denyTitle') + ' · ' : '') + uiLabel(verdict));
          badge.title = uiLabel('trial.exitScope');
          countryCell.append(badge);
        }
        row.append(address, node('td', '', item.provider || '—'), countryCell,
          verdict, node('td', '', scoreCell(item.history, profile)), node('td', '', delay),
          node('td', '', date), expiry, usage, node('td', '', item.note || '—'));
        if (networks) {
          const net = item.network;
          const prefix = node('td', 'mono', net.prefix || '—');
          if (net.shared) prefix.append(node('div', 'badge warn', uiLabel('comparison.shared')));
          const rate = net.checks > 0
            ? (net.passed / net.checks).toLocaleString(lang, {style:'percent', maximumFractionDigits:1}) +
              ' (' + net.passed + '/' + net.checks + ')' : '—';
          row.append(prefix, node('td', '', net.asn ? 'AS' + net.asn : '—'), node('td', '', rate));
        }
        rows.append(row);
      });

// The one-time permission for the whole computer. `kit` is described in `unblock.js`, where the cards are made.
function createStayAllowed(kit) {
  const {el, label, write, task, work, notice, state} = kit;
  const own = {device_refused: 'refused', device_timeout: 'refused', interrupted: 'refused', device_busy: 'busy',
    helper_folder_unavailable: 'folder', helper_not_registered: 'system', helper_silent: 'silent', helper_other: 'other',
    helper_left: 'left', helper_newer: 'newer'};
  kit.slot('stay-allowed').append(el('stay-open'));
  el('panel-body').append(el('stay'));

  /** One errand with the window of the system. Its failures never change the settings of the connection. */
  const errand = (action, fields, doing, done) => work('stay', async () => {
    notice('stay', {key: doing});
    try {
      await task(action, fields);
      notice('stay', {key: done, tone: 'good'});
    } catch (error) {
      if (error?.code === 'cancelled') return notice('stay');
      notice('stay', {key: 'stay.err.' + (own[error?.code] || 'any'), tone: 'bad', code: own[error?.code] ? '' : error?.code});
    }
  });
  el('stay-yes').addEventListener('click', () => errand('stay.allow', {agree: true}, 'stay.doing', 'stay.done'));
  el('stay-off').addEventListener('click', () => errand('stay.forget', {}, 'stay.leaving', 'stay.gone'));

  function render() {
    const found = state()?.stay || {}, now = found.state || 'absent', busy = kit.busy('stay');
    const mine = ['ready', 'unsure', 'silent', 'old', 'broken', 'newer'].includes(now);
    const offers = now === 'absent' && found.offered === true;
    const canAllow = offers || ['old', 'broken', 'silent'].includes(now);
    el('stay-open').hidden = !(mine || offers || now === 'other' && found.used);
    const heading = label(now === 'ready' ? 'stay.onTitle' : now === 'old' ? 'stay.oldTitle' : 'stay.title');
    write(el('stay-title'), heading);
    const sheetTitle = el('stay').querySelector('summary b');
    if (sheetTitle) write(sheetTitle, heading);
    if (kit.place?.() === 'stay') write(el('panel-title'), heading);
    const text = now === 'absent' && !offers ? '' : label('stay.' + (now === 'absent' ? 'offer' : now));
    write(el('stay-sub'), text);
    write(el('stay-text'), text);
    el('stay-how').hidden = !canAllow;
    el('stay-yes').hidden = !canAllow;
    write(el('stay-yes'), label(offers ? 'stay.yes' : 'stay.renew'));
    el('stay-off').hidden = !mine;
    el('stay-yes').disabled = el('stay-off').disabled = busy;
  }
  return {render, language: render, leave() {
    if (!kit.busy('stay')) notice('stay');
  }};
}

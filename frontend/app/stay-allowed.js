// The one-time permission for the whole computer. `kit` is described in `unblock.js`, where the cards are made.
function createStayAllowed(kit) {
  const {el, label, write, task, work, notice, state} = kit;
  const own = {device_refused: 'refused', device_timeout: 'refused', interrupted: 'refused', device_busy: 'busy',
    helper_folder_unavailable: 'folder', helper_not_registered: 'system', helper_silent: 'system', helper_other: 'other', helper_left: 'left'};
  let asking = false;
  kit.slot('stay-allowed').append(el('stay'));

  /** One errand with the window of the system. Its failures never change the settings of the connection. */
  function errand(action, fields, doing, done) {
    asking = false;
    return work('stay', async () => {
      notice('stay', {key: doing});
      try {
        await task(action, fields);
        notice('stay', {key: done, tone: 'good'});
      } catch (error) {
        if (error?.code === 'cancelled') return notice('stay');
        notice('stay', {key: 'stay.err.' + (own[error?.code] || 'any'), tone: 'bad', code: own[error?.code] ? '' : error?.code});
      }
    });
  }
  const show = open => {
    asking = open;
    render();
    el(open ? 'stay-yes' : 'stay-open').focus({preventScroll: true});
  };
  el('stay-open').addEventListener('click', () => show(true));
  el('stay-no').addEventListener('click', () => show(false));
  el('stay-yes').addEventListener('click', () => errand('stay.allow', {agree: true}, 'stay.doing', 'stay.done'));
  el('stay-off').addEventListener('click', () => errand('stay.forget', {}, 'stay.leaving', 'stay.gone'));

  function render() {
    const found = state()?.stay || {}, now = found.state || 'absent', busy = kit.busy('stay');
    const mine = ['ready', 'old', 'broken'].includes(now), offers = now === 'absent' && found.offered === true;
    // After "Ask me every time again" the answer stays until another page is opened.
    el('stay').hidden = !(mine || offers || now === 'other' && found.used || busy || el('stay-message').childElementCount);
    if (!offers && now !== 'old' && now !== 'broken') asking = false;
    write(el('stay-title'), label(mine && now !== 'broken' ? 'stay.onTitle' : 'stay.title'));
    write(el('stay-text'), now === 'absent' && !offers ? '' : label('stay.' + (now === 'absent' ? 'offer' : now)));
    el('stay-ask').hidden = !asking || busy;
    el('stay-open').hidden = asking || busy || !(offers || now === 'old' || now === 'broken');
    write(el('stay-open'), label(offers ? 'stay.open' : 'stay.renew'));
    el('stay-open').setAttribute('aria-expanded', String(asking));
    el('stay-yes').hidden = el('stay-no').hidden = !asking || busy;
    el('stay-off').hidden = asking || busy || !mine;
  }
  return {render, language: render, leave() {
    asking = false;
    if (!kit.busy('stay')) notice('stay');
  }};
}

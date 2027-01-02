// Two lines of the first page. After a connection: how long it was, through which country and how much came and went.
// After a search that has found nothing: whether the servers themselves work. Both answers are on this computer already.
function createSessionEnd(kit) {
  const {el, act, countryName, size, span, part, session, auto, state} = kit;
  const label = (key, values) => kit.label('ended.' + key, values);
  if (!part('session-end')) return {render() {}};
  const card = el('ended'), robots = el('robots');
  const HOUR = 3600;                            // As in service/controls/ended.py: after that it is no news any more.
  let lists = null, asked = '', old = null, closed = 0;
  const last = () => state()?.ended?.at === closed ? null : state()?.ended;
  el('tile-country').after(card);
  el('helps').before(robots);

  const ago = stamp => {
    const minutes = Math.max(1, Math.round((Date.now() / 1000 - stamp) / 60)), words = new Intl.RelativeTimeFormat(lang, {numeric: 'always'});
    return minutes < 60 ? words.format(-minutes, 'minute') : words.format(-Math.round(minutes / 60), 'hour');
  };
  function draw() {
    const quiet = session().phase === 'stopped' && !auto().running && el('helps').hidden;
    const ended = last();
    card.hidden = !(quiet && ended && Date.now() / 1000 - ended.at < HOUR);
    clearTimeout(old);                          // Nobody asks the program while nothing happens, so the page ends the line itself.
    if (!card.hidden) {
      old = setTimeout(draw, (ended.at + HOUR) * 1000 - Date.now() + 1000);
      el('ended-title').textContent = label('title', {time: span(ended.seconds)});
      el('ended-more').textContent = [ended.country && countryName(ended.country), ended.bytes >= 1e6 && size(ended.bytes)].filter(Boolean).join(' · ');
    }
    // Another network, a wrong clock or a list of the person's own explain it better, and each has its own words.
    const silent = !el('helps').hidden && auto().code === 'nothing_worked' && auto().network !== 'limited' && !session().reason && kit.options().allow_public === true;
    robots.hidden = !(silent && lists);
    if (!robots.hidden) robots.textContent = lists.recent ? label('robots', {count: lists.count, ago: ago(lists.at)}) : label('old');
    return silent;
  }
  el('ended-close').onclick = () => { closed = last()?.at ?? 0; draw(); act('session.forget').catch(() => {}); el('connect').focus(); };
  return {
    render() {
      // One question at every end of a search, and none while the page only repeats itself.
      const silent = draw(), now = [session().phase, auto().running, auto().code].join();
      if (now === asked) return;
      asked = now;
      // Only a look: nothing has changed, so the state need not be read again.
      if (silent) api('/api/unblock', {action: 'lists.robots'}).then(reply => { if (reply?.ok) { lists = reply; draw(); } }, () => {});
    },
    language: draw,
  };
}

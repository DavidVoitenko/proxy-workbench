// One tile on the page "Internet": this computer prints on something at home, and the local access was closed once and
// forgotten. `home-gateway.js` makes it with the `kit` of `unblock.js`. A press leads to the card that opens the access again.
function createHomePrinter(kit) {
  const {el, act, session, opened} = kit;
  let away = false, asked = '', looking = false, visited = false, seq = 0;
  el('tile-asking').after(el('home-printer'));

  async function look(mark, id) {
    looking = true;
    let found = false;
    try {
      found = (await act('nearby.status')).printer === true;
    } catch { found = false; } finally { looking = false; }
    if (id !== seq) return;
    away = found;
    asked = mark;                               // Also after an error. The next connection asks again, and nobody in between.
    render();
  }
  function render() {
    const now = session(), whole = now.device === true && now.phase === 'connected';
    if (opened('nearby')) visited = true;
    else if (visited) {                         // The rules may be others after that card.
      visited = false;
      asked = '';
      seq += 1;
    }
    const mark = whole ? String(now.since) : '';
    if (!whole) {
      away = false;
      asked = '';
      seq += 1;
    } else if (asked !== mark && !looking) look(mark, ++seq);
    el('home-printer').hidden = !away;
  }
  return {render};
}

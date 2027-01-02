// One tile on the page "Internet": this computer prints on something at home, and our own rules keep the two apart.
// `home-gateway.js` makes it with the `kit` of `unblock.js`. It appears only then, and a press leads to the card that helps.
function createHomePrinter(kit) {
  const {el, label, write, act, session, opened} = kit;
  let why = '', asked = '', looking = false, visited = false;
  el('tile-asking').after(el('home-printer'));

  async function look(mark) {
    looking = true;
    try {
      why = (await act('nearby.status')).printer || '';
      asked = mark;
    } catch { why = ''; } finally { looking = false; }
    render();
  }
  function render() {
    const now = session(), whole = now.device === true && now.phase === 'connected';
    if (opened('nearby')) visited = true;
    else if (visited) {                         // The rules may be others after that card.
      visited = false;
      asked = '';
    }
    const mark = whole ? String(now.since) : '';
    if (!whole) {
      why = '';
      asked = '';
    } else if (asked !== mark && !looking) look(mark);
    el('home-printer').hidden = !why;
    if (why) write(el('home-printer-text'), label('printer.' + why));
  }
  el('home-printer').addEventListener('click', () => {
    // The card only reads when it opens. This press is the one that it waits for, and it says so before.
    if (why === 'search') setTimeout(() => el('nearby-check').click());
  });
  return {render, language: render};
}

// The way in without an open port: the offer of a meeting point, one for the way home and one for sharing.
// Nothing is asked of any server before the person has pressed the button of this box.
function createMeetingBox({box, action, label, node, button, write, task, run, ready, titled = true}) {
  const text = (key, values) => label('meeting.' + key, values);
  const say = (tag, cls, key) => {
    const item = node(tag, cls, text(key));
    item.dataset.i18n = 'workspace.unblock.meeting.' + key;     // The page translates it again with everything else.
    return item;
  };
  const field = (key, type) => {
    const line = node('label'), input = node('input');
    Object.assign(input, {type, dir: 'ltr', maxLength: 256, spellcheck: false, autocomplete: 'off'});
    input.setAttribute('autocapitalize', 'off');
    line.append(say('span', '', key), input);
    return [line, input];
  };
  const [placeLine, place] = field('address', 'text'), [keyLine, key] = field('token', 'password');
  const facts = node('ul'), own = node('details'), fieldLines = node('div', 'ob-lines'), said = node('p'), actions = node('div', 'ob-actions');
  facts.append(...['sees', 'public', 'needs'].map(name => say('li', '', name)));
  own.dataset.toolExclude = '';
  fieldLines.append(placeLine, keyLine, say('p', 'hint', 'ownHint'));
  own.append(say('summary', '', 'own'), fieldLines);
  said.setAttribute('role', 'status');
  const check = button('meeting.check', () => run(async () => {
    found = null;
    draw();
    found = await task(action, fields());
    draw();
    if (found.state === 'ready') await ready?.(found);
  }), 'button primary');
  check.dataset.i18n = 'workspace.unblock.meeting.check';
  actions.append(check);
  if (titled) box.append(say('strong', '', 'title'));       // A part that folds has it in its first line already.
  box.append(say('p', 'hint', 'how'), facts, own, actions, say('p', 'hint', 'checkHint'), said);
  let found = null;

  const fields = () => ({address: place.value.trim(), token: key.value.trim()});
  const words = state => state === 'ready' ? (found.only_ipv6 ? text('s.ipv6') : text('s.ready')) :
    label('err.' + state.replace(/_(.)/g, (_, letter) => letter.toUpperCase()));
  function draw() {
    write(said, found ? words(found.state) : '');
    said.hidden = !found;
  }
  // Another meeting point is another question.
  for (const input of [place, key]) input.addEventListener('input', () => { found = null; draw(); });
  draw();
  return {
    draw, fields,
    get usable() { return found?.state === 'ready'; },
    forget() { found = null; key.value = ''; draw(); },
    /** The own meeting point of the last time. Its token stays with the service, an empty field means the same one. */
    fill(saved) {
      if (saved?.own && !place.value) {
        place.value = saved.own;
        own.open = true;
      }
    }
  };
}

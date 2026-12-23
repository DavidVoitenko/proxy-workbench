// The switch of the quiet sign that leads to the project, and the sign for reports that the page makes itself.
// The server decides whether it is shown. Until it has answered there is no sign.
(() => {
  'use strict';
  const box = document.getElementById('ob-sign');
  const input = document.getElementById('ob-sign-on');
  const note = document.getElementById('ob-sign-note');
  let state = null, busy = false;

  window.projectSign = () => {
    if (!state?.shown) return '';
    // Saved reports promise to hold no links, so the address is text.
    const line = document.createElement('p');
    line.append(t('tray.about'), document.createElement('br'), state.url.replace('https://', ''));
    return line.outerHTML;
  };
  if (!box || !input || !note) return;

  function render() {
    box.hidden = !state;
    if (!state) return;
    input.checked = state.shown;
    input.disabled = busy || state.fixed;
    note.textContent = state.fixed ? t('projectSign.fixed') : '';
  }

  async function ask(body) {
    const next = await api('/api/project-sign', body);
    if (!next.ok) throw new Error(next.code);
    state = next;
  }

  input.addEventListener('change', async () => {
    busy = true;
    const wanted = input.checked;
    input.disabled = true;
    try {
      await ask({action: 'save', shown: wanted});
    } catch (error) {
      toast(t('projectSign.failed'), true);
    } finally {
      busy = false;
      render();
    }
  });
  document.addEventListener('pwb:language', render);
  ask({action: 'status'}).then(render, () => {});
})();

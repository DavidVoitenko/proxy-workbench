// The page that a bookmark shows while the program is closed. It asks the program quietly and opens it as soon as it answers.
(() => {
  'use strict';
  const look = document.querySelector('.gone-look'), bye = document.querySelector('.gone-forget');
  let wake = null, ended = false;
  const rest = time => new Promise(resolve => { wake = resolve; setTimeout(resolve, time); });
  async function answers() {
    try {
      const reply = await fetch('/', {method: 'HEAD', cache: 'no-store', credentials: 'omit', signal: AbortSignal.timeout(4000)});
      return String(reply.headers.get('Server')).startsWith('ProxyWorkbench/');
    } catch { return false; }
  }
  look.onclick = () => wake?.();
  document.addEventListener('visibilitychange', () => { if (!document.hidden) wake?.(); });
  // Whoever has removed the program does not want to meet it here again.
  bye.onclick = async () => {
    ended = true;
    try {
      for (const one of await navigator.serviceWorker.getRegistrations()) await one.unregister();
      await caches.delete('program-closed');
    } catch { /* Nothing is kept. */ }
    const words = document.createElement('p');
    words.className = 'gone-lead';
    words.setAttribute('role', 'status');
    words.textContent = bye.dataset.done;
    document.querySelector('.gone-card').replaceChildren(words);
  };
  (async () => {
    for (let turn = 0; !ended; turn++) {
      if (await answers() && !ended) return location.reload();
      await rest(turn < 60 ? 1500 : 5000);
    }
  })();
})();

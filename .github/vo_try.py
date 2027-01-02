"""Temporary: which kind of live region does VoiceOver in Safari read with its new text?"""
import http.server, subprocess, sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path('packaging/native_checks').resolve()))
import screen_reader_macos as vo
from split_tun import wait
SR = 'position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap'
PAGE = f'''<!doctype html><html lang="en"><title>Trial</title><body><h1 tabindex="-1" id="h">Trial page</h1><button id="b">Start</button>
<span id="alpha" role="status" aria-live="polite" style="{SR}">alpha zero</span>
<span id="bravo" aria-live="polite" style="{SR}">bravo zero</span>
<p id="charlie" role="status" aria-live="polite">charlie zero</p>
<span id="delta" role="status" aria-live="polite" style="{SR}">delta zero</span>
<span id="echo" role="status" aria-live="polite" style="{SR}">echo zero</span>
<section aria-labelledby="foxtrot"><h2><span id="foxtrot" role="status" aria-live="polite" style="{SR}">foxtrot zero</span></h2></section>
<p id="golf" aria-live="polite">golf zero</p>
<span id="hotel" role="status" aria-live="polite" aria-atomic="false" style="{SR}">hotel zero</span>
<h2><span id="india" role="status" aria-live="polite" style="{SR}">india zero</span></h2>
<script>
const words = ['one', 'two', 'three'], names = ['alpha', 'bravo', 'charlie', 'delta', 'echo', 'foxtrot', 'golf', 'hotel', 'india'];
const put = (name, text) => {{ const node = document.getElementById(name);
  if (name === 'delta') requestAnimationFrame(() => requestAnimationFrame(() => node.textContent = text));
  else if (name === 'echo') {{ node.textContent = ''; setTimeout(() => node.textContent = text, 150); }}
  else node.textContent = text; }};
document.getElementById('b').addEventListener('click', () => {{ let at = 0;
  const next = () => {{ if (at >= names.length * words.length) return; put(names[Math.floor(at / 3)], names[Math.floor(at / 3)] + ' ' + words[at % 3]); at++; setTimeout(next, 5000); }}; next(); }});
document.getElementById('b').focus();
</script>'''
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers(); self.wfile.write(PAGE.encode())
    def log_message(self, *a): pass
server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
threading.Thread(target=server.serve_forever, daemon=True).start()
vo.disposable(('darwin',))
vo.allow()
reader = vo.VoiceOver()
subprocess.run(['/usr/bin/open', '-a', 'Safari', f'http://127.0.0.1:{server.server_port}/'], check=True)
time.sleep(8); wait(vo.front, 'front', 60, 1); time.sleep(6)
reader.press('tab'); time.sleep(6)
print('---- start', file=sys.stderr, flush=True)
reader.press('enter')
time.sleep(150)

// 8D Chess on the web: instead of the engine server on your PC (http://127.0.0.1:8766), requests to it are answered
// by the same Python engine running in a background worker in this page (engine-worker.js). Online, a guest's
// requests travel to the host's engine instead (see chess-online.js), so everyone plays in the host's one game.
(function () {
  const ENGINE_RE = /^https?:\/\/(127\.0\.0\.1|localhost):87\d\d/;
  const realFetch = window.fetch.bind(window);
  let worker = null, nextId = 1; const waiting = new Map();
  const W = window.ChessWeb = { status: 'starting', remote: null, onStatus: null };

  // ── a little status box while Python loads (it's a ~15 MB download the first time, then cached) ──
  let box = null;
  function showStatus(txt, err) {
    if (!box) { box = document.createElement('div');
      box.style.cssText = 'position:fixed;left:50%;top:18px;transform:translateX(-50%);z-index:99999;padding:9px 18px;border:1px solid #3ecfcf;background:#06101ef0;color:#9ff;font:13px "Courier New",monospace;letter-spacing:.08em;border-radius:4px;pointer-events:none';
      (document.body || document.documentElement).appendChild(box); }
    box.textContent = txt; box.style.borderColor = err ? '#f55' : '#3ecfcf'; box.style.color = err ? '#f99' : '#9ff'; box.style.display = '';
  }
  function hideStatus() { if (box) box.style.display = 'none'; }

  function startWorker() {
    if (worker) return worker;
    worker = new Worker('engine-worker.js');
    worker.onmessage = e => { const m = e.data;
      if (m.status) { W.status = m.status;
        if (m.status === 'ready') hideStatus();
        else if (m.status === 'error') showStatus('ENGINE FAILED TO LOAD — ' + m.error, true);
        else showStatus(m.status + ' (first time can take a minute)');
        if (W.onStatus) W.onStatus(m.status); return; }
      const w = waiting.get(m.id); if (w) { waiting.delete(m.id); w(m); } };
    return worker;
  }
  // run one engine request here: {method, path, body} → {code, data}
  W.local = (method, path, body) => new Promise(res => { const id = nextId++; waiting.set(id, res); startWorker().postMessage({ id, method, path, body }); });

  window.fetch = function (input, init) {
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    if (!ENGINE_RE.test(url)) return realFetch(input, init);
    const u = new URL(url), path = u.pathname + u.search, method = ((init && init.method) || 'GET').toUpperCase();
    const body = init && typeof init.body === 'string' ? init.body : '';
    const go = W.remote ? W.remote(method, path, body) : W.local(method, path, body);   // online guest: ask the host's engine
    return go.then(r => {
      if (W.onReply) try { W.onReply(method, path, body, r); } catch (e) { console.warn(e); }
      return new Response(JSON.stringify(r.data), { status: r.code || 200, headers: { 'Content-Type': 'application/json' } });
    });
  };
  W.realFetch = realFetch;
  // start loading Python straight away (a guest that joins someone else never needs its own engine, but loading is harmless)
  if (!/[?&]join=/.test(location.search)) addEventListener('DOMContentLoaded', () => { showStatus('Loading Python… (first time can take a minute)'); startWorker(); });
})();

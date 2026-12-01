// 8D Chess — ONLINE PLAY. One player HOSTS a game (their browser runs it) and gets a 4-letter code; friends JOIN with the
// code and each takes one of the human seats (the host is P1, friends are P2, P3 … in the order they join). The AI plays
// every other seat. The browsers talk directly (WebRTC), using the free PeerJS service only to find each other.
//   start.html          — HOST ONLINE / JOIN buttons
//   visualizer.html     — 6D–8D: a friend's page sends its engine requests to the host's engine (engine-web.js),
//                         watches the game through the engine's move list, and takes its own seat's turns
//   chess-classic.html  — 2D–5D: the host's game sends every move to the friends' pages, which replay it
(function () {
  const Q = new URLSearchParams(location.search);
  const PAGE = /visualizer/.test(location.pathname) ? 'vis' : /chess-classic/.test(location.pathname) ? 'classic' : 'start';
  const JOIN = (Q.get('join') || '').toUpperCase(), HOSTING = Q.get('host') === '1';
  const PREFIX = 'ndchess-', CODES = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
  const O = window.ChessOnline = { role: HOSTING && PAGE !== 'start' ? 'host' : JOIN && PAGE !== 'start' ? 'guest' : null, code: JOIN, seat: null };
  if (O.role === 'guest' && PAGE === 'vis') window.CHESS_GUEST = true;

  function loadPeer() { return window.Peer ? Promise.resolve() : new Promise((ok, no) => { const s = document.createElement('script');
    s.src = 'https://cdn.jsdelivr.net/npm/peerjs@1.5.4/dist/peerjs.min.js'; s.onload = () => ok(); s.onerror = () => no(new Error('could not load the connection library — are you online?'));
    document.head.appendChild(s); }); }
  const send = (c, m) => { try { if (c && c.open) c.send(m); } catch (e) { console.warn('chess online send', e); } };
  const humans = () => Math.max(1, parseInt(Q.get('humans') || '1'));
  const dims = () => parseInt(Q.get('dims') || '8');

  // ── a small panel in the corner ──
  let panel = null;
  function show(html) { if (!document.body) { addEventListener('DOMContentLoaded', () => show(html), { once: true }); return; }
    if (!panel) { panel = document.createElement('div');
      panel.style.cssText = 'position:fixed;right:12px;top:12px;z-index:99998;max-width:320px;padding:10px 14px;border:1px solid #ffb030;background:#0a0804ee;color:#ffd890;font:12px/1.6 "Courier New",monospace;letter-spacing:.05em;border-radius:4px';
      document.body.appendChild(panel); }
    panel.innerHTML = html; }

  // ══════════════════════ START PAGE ══════════════════════
  if (PAGE === 'start') {
    addEventListener('DOMContentLoaded', () => {
      const ctl = document.getElementById('game-controls'); if (!ctl) return;
      const box = document.createElement('div');
      box.style.cssText = 'margin:14px auto 0;display:flex;gap:10px;align-items:center;justify-content:center;flex-wrap:wrap;font:13px "Courier New",monospace;color:#ffd890';
      box.innerHTML = `<button id="ol-host" class="launch-btn" style="border-color:#ffb030;color:#ffb030">🌐 HOST ONLINE</button>
        <span style="opacity:.6">or join a friend:</span>
        <input id="ol-code" maxlength="4" placeholder="CODE" autocomplete="off" spellcheck="false" style="width:6.5em;font:bold 18px 'Courier New',monospace;letter-spacing:.3em;text-align:center;text-transform:uppercase;background:#020810;color:#ffd040;border:1px solid #ffb030;padding:6px">
        <button id="ol-join" class="launch-btn" style="border-color:#ffb030;color:#ffb030">JOIN</button>
        <div id="ol-msg" style="flex-basis:100%;text-align:center;min-height:1.4em;color:#ffb030"></div>`;
      ctl.after(box);
      const msg = t => document.getElementById('ol-msg').textContent = t;
      document.getElementById('ol-host').onclick = () => {
        const d = window.selectedDims || (typeof selectedDims !== 'undefined' ? selectedDims : null);
        const h = parseInt(document.getElementById('human-count').value || '0');
        if (!d) return msg('Pick a board first (2D … 8D).');
        if (h < 2) return msg('Set "Human players" to 2 or more: you plus each friend.');
        location.href = `${d <= 5 ? 'chess-classic.html' : 'visualizer.html'}?dims=${d}&humans=${h}&host=1`; };
      const join = async () => {
        const code = document.getElementById('ol-code').value.toUpperCase().replace(/[^A-Z0-9]/g, '');
        if (code.length !== 4) return msg('Type the 4-letter code your friend sees.');
        msg('Connecting to ' + code + '…');
        try { await loadPeer(); } catch (e) { return msg(e.message); }
        const peer = new Peer(); let done = false;
        const fail = t => { if (done) return; done = true; msg(t); try { peer.destroy(); } catch (_) {} };
        peer.on('error', e => fail(e.type === 'peer-unavailable' ? `No game with code ${code} — check the code, and that your friend is still hosting.` : 'Connection problem: ' + (e.type || e.message)));
        peer.on('open', () => { const c = peer.connect(PREFIX + code, { reliable: true });
          c.on('open', () => send(c, { t: 'info' }));
          c.on('data', m => { if (!m || m.t !== 'info' || done) return; done = true;
            if (!m.free) { msg('That game has no free seats.'); peer.destroy(); return; }
            location.href = `${m.page}?dims=${m.dims}&humans=${m.humans}&join=${code}${m.game ? '&game_id=' + m.game : ''}`; }); });
        setTimeout(() => fail('No answer from ' + code + '.'), 15000); };
      document.getElementById('ol-join').onclick = join;
      document.getElementById('ol-code').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); join(); } });
    });
    return;
  }
  if (!O.role) return;

  // ══════════════════════ HOST ══════════════════════
  if (O.role === 'host') {
    const H = humans(), seats = {};             // seat → connection (seat 0 is you)
    const conns = new Set(); let peer = null, started = PAGE !== 'vis', startCb = null;
    const waitingRemote = {};                   // vis: seat → resolve, while the game waits on that friend
    const tokens = {};
    O.isRemote = pid => pid > 0 && pid < H;
    O.nameOf = pid => seats[pid] ? 'P' + (pid + 1) : 'a friend to take P' + (pid + 1);
    O.whenStart = () => started ? Promise.resolve() : new Promise(r => { startCb = r; });
    const freeSeat = () => { for (let s = 1; s < H; s++) if (!seats[s]) return s; return null; };
    const seatOf = c => { for (const s in seats) if (seats[s] === c) return +s; return null; };
    function render() {
      let h = `<b style="color:#ffb030;letter-spacing:.2em">ONLINE · CODE <span style="color:#ffd040;font-size:16px">${O.code || '····'}</span></b><br>`;
      h += `P1 — you<br>`;
      for (let s = 1; s < H; s++) h += `P${s + 1} — ${seats[s] ? '<span style="color:#7f7">friend connected</span>' : '<span style="opacity:.6">waiting for a friend…</span>'}<br>`;
      h += `<span style="opacity:.6">Friends: open the game, pick JOIN and type the code.</span>`;
      if (!started) h += `<br><button id="ol-start" style="margin-top:8px;font:bold 13px 'Courier New',monospace;letter-spacing:.15em;padding:6px 12px;background:#1a1204;color:#ffd040;border:1px solid #ffb030;cursor:pointer">▶ START GAME</button>`;
      show(h); const b = document.getElementById('ol-start');
      if (b) b.onclick = () => { started = true; render(); broadcast({ t: 'started' }); if (startCb) startCb(); }; }
    const broadcast = (m, except) => { for (const c of conns) if (c !== except) send(c, m); };

    // vis: remember each seat's secret token from the engine, so a friend's move for their seat is accepted
    if (PAGE === 'vis' && window.ChessWeb) ChessWeb.onReply = (method, path, body, r) => {
      if (path.startsWith('/new_game') && r.data && r.data.tokens) Object.assign(tokens, r.data.tokens); };
    O.waitRemote = pid => new Promise(res => { waitingRemote[pid] = res; if (seats[pid]) send(seats[pid], { t: 'turn', pid }); render(); });

    async function handle(c, m) {
      if (m.t === 'info') { send(c, { t: 'info', page: PAGE === 'vis' ? 'visualizer.html' : 'chess-classic.html', dims: dims(), humans: H, free: freeSeat() != null, game: PAGE === 'vis' ? `vis${dims()}d` : '' }); return; }
      if (m.t === 'hello') { let s = seatOf(c); if (s == null) s = freeSeat();
        if (s == null) { send(c, { t: 'full' }); setTimeout(() => c.close(), 500); return; }
        seats[s] = c; send(c, { t: 'welcome', seat: s, started }); render();
        if (PAGE === 'classic') classicSnap(c);
        if (PAGE === 'vis' && waitingRemote[s]) send(c, { t: 'turn', pid: s });
        return; }
      const s = seatOf(c); if (s == null) return;
      if (PAGE === 'vis' && m.t === 'req') {          // a friend's engine request → our engine
        const ok = m.method === 'GET' ? /^\/(ping|state|moves|legal_moves|dashboard|config|stats)\b/.test(m.path) : m.path.startsWith('/apply_move');
        if (!ok) { send(c, { t: 'res', id: m.id, code: 403, data: { ok: false, error: 'not allowed online' } }); return; }
        let body = m.body;
        if (m.path.startsWith('/apply_move')) { let b = {}; try { b = JSON.parse(body || '{}'); } catch (_) {}
          if (b.player !== s || !waitingRemote[s]) { send(c, { t: 'res', id: m.id, code: 403, data: { ok: false, error: 'not your turn' } }); return; }
          b.token = tokens[s] ?? tokens[String(s)]; body = JSON.stringify(b);
          const r = await ChessWeb.local(m.method, m.path, body); send(c, { t: 'res', id: m.id, code: r.code, data: r.data });
          if (r.data && r.data.ok && r.data.turn) { if (window.VIS_applyRemote) VIS_applyRemote(s, b.from, b.to, r.data.turn);
            const res = waitingRemote[s]; delete waitingRemote[s]; render(); if (res) res(); }
          return; }
        const r = await ChessWeb.local(m.method, m.path, body); send(c, { t: 'res', id: m.id, code: r.code, data: r.data }); return; }
      if (PAGE === 'classic' && m.t === 'mymv') { if (G && G.cur === s) classicApply(m.fc, m.mv, c); return; }
    }
    function drop(c) { conns.delete(c); const s = seatOf(c); if (s != null) delete seats[s]; render(); }
    (async () => {
      try { await loadPeer(); } catch (e) { show('ONLINE: ' + e.message); return; }
      const open = () => { O.code = Array.from({ length: 4 }, () => CODES[Math.floor(Math.random() * CODES.length)]).join('');
        peer = new Peer(PREFIX + O.code);
        peer.on('open', render);
        peer.on('connection', c => { conns.add(c); c.on('data', m => m && handle(c, m)); c.on('close', () => drop(c)); c.on('error', () => drop(c)); });
        peer.on('error', e => { if (e.type === 'unavailable-id') { try { peer.destroy(); } catch (_) {} open(); } else show('ONLINE: connection problem — ' + (e.type || e.message)); }); };
      if (document.body) open(); else addEventListener('DOMContentLoaded', open);
    })();

    // classic: every move made here goes to the friends; a friend's move comes back through classicApply
    let fromNet = null;
    function classicSnap(c) { if (typeof G === 'undefined' || !G) return;
      send(c, { t: 'snap', pieces: G.pieces, cur: G.cur, kills: G.kills, caps: G.caps, lost: G.lost, moves: G.moves }); }
    const queue = [];
    function classicApply(fc, mv, origin) { queue.push([fc, mv, origin]); pumpQ(); }
    function pumpQ() { if (!queue.length) return; if (moveLock) return setTimeout(pumpQ, 60);
      const [fc, mv, origin] = queue.shift(); fromNet = origin; try { execMove(fc, mv); } finally { fromNet = null; } if (queue.length) setTimeout(pumpQ, 60); }
    if (PAGE === 'classic') addEventListener('load', () => {
      const orig = window.execMove;
      window.execMove = function (fc, mv) { const was = moveLock, origin = fromNet; orig(fc, mv);
        if (!was && moveLock) broadcast({ t: 'mv', fc, mv }, origin); };   // (it really moved: pass it on, except back to whoever sent it)
    });
  }

  // ══════════════════════ GUEST ══════════════════════
  if (O.role === 'guest') {
    let conn = null, nextId = 1; const pend = new Map(), outbox = [];
    const status = t => show(`<b style="color:#ffb030;letter-spacing:.2em">ONLINE · ${O.code}</b><br>${t}`);
    // vis: engine requests go to the host's engine
    if (PAGE === 'vis' && window.ChessWeb) ChessWeb.remote = (method, path, body) => new Promise(res => { const id = nextId++; pend.set(id, res);
      const m = { t: 'req', id, method, path, body }; if (conn && conn.open && O.seat != null) send(conn, m); else outbox.push(m); });
    function onMsg(m) {
      if (m.t === 'welcome') { O.seat = m.seat; status(`You're <b style="color:#ffd040">P${m.seat + 1}</b>. ${m.started ? '' : 'Waiting for your friend to start the game…'}`);
        while (outbox.length) send(conn, outbox.shift()); if (PAGE === 'classic') classicSetup(); return; }
      if (m.t === 'full') { status('That game has no free seats.'); return; }
      if (m.t === 'started') { status(`You're <b style="color:#ffd040">P${O.seat + 1}</b>. The game is on.`); return; }
      if (m.t === 'res') { const r = pend.get(m.id); if (r) { pend.delete(m.id); r({ code: m.code, data: m.data }); } return; }
      if (m.t === 'turn') { const go = () => window.VIS_guestTurn ? VIS_guestTurn(m.pid) : setTimeout(go, 300); go(); return; }
      if (m.t === 'snap') { classicSnapIn(m); return; }
      if (m.t === 'mv') { classicApply(m.fc, m.mv); return; }
    }
    // classic: the host runs the AI; we replay the host's moves and send our own
    let netMove = false; const queue = [];
    function classicSetup() { HUMANS = new Set([O.seat]); WATCHMODE = false; window.doAIMove = function () {}; }
    function classicSnapIn(m) { const go = () => { if (typeof G === 'undefined' || !G || moveLock) return setTimeout(go, 100);
        if (aiTimer) clearTimeout(aiTimer); G.pieces = m.pieces; G.cur = m.cur; if (m.kills) { G.kills = m.kills; G.caps = m.caps; G.lost = m.lost; G.moves = m.moves; }
        G.gameOver = false; pidxRebuild(); renderAll(); }; go(); }
    function classicApply(fc, mv) { queue.push([fc, mv]); pumpQ(); }
    function pumpQ() { if (!queue.length) return; if (typeof G === 'undefined' || !G || moveLock) return setTimeout(pumpQ, 60);
      const [fc, mv] = queue.shift(); netMove = true; try { execMove(fc, mv); } finally { netMove = false; } if (queue.length) setTimeout(pumpQ, 60); }
    if (PAGE === 'classic') addEventListener('load', () => {
      const orig = window.execMove;
      window.execMove = function (fc, mv) { const was = moveLock; const p = G && G.pieces[gK(fc)]; orig(fc, mv);
        if (!netMove && !was && moveLock && p && p.pid === O.seat) send(conn, { t: 'mymv', fc, mv }); };
      window.doAIMove = function () {};   // the host plays the AI seats
    });
    (async () => {
      status('Connecting…');
      try { await loadPeer(); } catch (e) { status(e.message); return; }
      const peer = new Peer();
      peer.on('error', e => status(e.type === 'peer-unavailable' ? 'Your friend\'s game isn\'t there any more.' : 'Connection problem — ' + (e.type || e.message)));
      peer.on('open', () => { conn = peer.connect(PREFIX + O.code, { reliable: true });
        conn.on('open', () => send(conn, { t: 'hello' }));
        conn.on('data', m => m && onMsg(m));
        conn.on('close', () => status('<span style="color:#f77">The host left — the game is over.</span>')); });
    })();
  }
})();

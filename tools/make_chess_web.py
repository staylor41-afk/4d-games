"""Build the web version of 8D Chess into F:/4d-games/8d-chess from the game in F:/8d chess.
Copies the pages and the Python engine, then hooks in the in-browser engine (engine-web.js) and online play
(chess-online.js) with a few small, checked edits. Run it again whenever the game changes.
The source folder F:/8d chess is only read, never written."""
import shutil, os
SRC = 'F:/8d chess'
DST = 'F:/4d-games/8d-chess'
os.makedirs(DST, exist_ok=True)

def rep(s, a, b, name):
    assert s.count(a) == 1, f'{name}: expected one match for {a[:70]!r}, found {s.count(a)}'
    return s.replace(a, b)

def page(name, inject_head, edits=()):
    s = open(os.path.join(SRC, name), encoding='utf-8').read()
    for a, b in edits: s = rep(s, a, b, name)
    s = rep(s, '<head>', '<head>\n' + inject_head, name)
    open(os.path.join(DST, name), 'w', encoding='utf-8', newline='').write(s)

shutil.copy(os.path.join(SRC, 'engine_py.py'), os.path.join(DST, 'engine_py.py'))

page('start.html', '<script src="chess-online.js"></script>')

page('chess-classic.html', '<script src="chess-online.js"></script>', [
    # online host: a friend's seat is played from the friend's screen, not by clicking here
    ("if(!G||G.gameOver||G.spectating||!isHuman(G.cur)||paused)return;",
     "if(!G||G.gameOver||G.spectating||!isHuman(G.cur)||paused||(window.ChessOnline&&ChessOnline.isRemote&&ChessOnline.isRemote(G.cur)))return;"),
])

page('visualizer.html', '<script src="engine-web.js"></script>\n<script src="chess-online.js"></script>', [
    # a friend's page follows the host's game like a spectator…
    ("  if (SPECTATE) {\n    // ── Spectator mode: watch the genetic runner",
     "  if (window.CHESS_GUEST) { spectating=true; status.textContent='⬤ joining your friend\\'s game…'; spectatorLoop(); }\n"
     "  else if (SPECTATE) {\n    // ── Spectator mode: watch the genetic runner"),
    # …and the host's game waits for START
    ("  if (!SPECTATE) gameLoop();",
     "  if (!SPECTATE && !window.CHESS_GUEST) (window.ChessOnline&&ChessOnline.role==='host'?ChessOnline.whenStart():Promise.resolve()).then(gameLoop);"),
    # host: a friend's seat waits for the friend's move
    ("    if (HUMAN_PLAYERS.has(cur)) {\n",
     "    if (HUMAN_PLAYERS.has(cur) && window.ChessOnline && ChessOnline.isRemote && ChessOnline.isRemote(cur)) {\n"
     "      activePid=cur; dirty=true; status.textContent=`⬤ WAITING FOR ${ChessOnline.nameOf(cur)}`; status.style.color=PCOL[cur].getStyle();\n"
     "      await ChessOnline.waitRemote(cur); cur=(cur+1)%NP; continue;\n    }\n"
     "    if (HUMAN_PLAYERS.has(cur)) {\n"),
    # a friend's own move shows up through the move list (don't apply it twice)
    ("    if (d.ok && d.turn) {\n      const pt = TYPE_MAP[d.turn.piece_type] ?? d.turn.piece_type;",
     "    if (d.ok && d.turn && !window.CHESS_GUEST) {\n      const pt = TYPE_MAP[d.turn.piece_type] ?? d.turn.piece_type;"),
    # hooks for chess-online.js
    ("async function applyHumanMove(fromKey, to) {",
     "window.VIS_applyRemote=(pid,from,to,t)=>{ const pt=TYPE_MAP[t.piece_type]??t.piece_type; applyMove(from,to,pt,t.captured_type,t.captured_pid,t.alive);\n"
     "  activePid=pid; turnNum=t.turn_number??turnNum+1; updateAllianceHud(t.alliances); updateCainHud(t.cain_points); dirty=true; };\n"
     "window.VIS_guestTurn=pid=>{ humanTurnPid=pid; humanTurnActive=true; activePid=pid; dirty=true; const st=document.getElementById('status');\n"
     "  st.textContent=`★ YOUR TURN · P${pid+1}`; st.style.color=PCOL[pid].getStyle(); document.getElementById('human-banner').classList.add('active');\n"
     "  document.getElementById('banner-text').textContent=`YOUR TURN · P${pid+1} — click one of your pieces`; controls.autoRotate=false; };\n"
     "window.VIS_test={ move:(fromKey,to)=>applyHumanMove(fromKey,to), board:()=>board, get turn(){ return humanTurnActive?humanTurnPid:null; }, get turnNum(){ return turnNum; } };\n"
     "async function applyHumanMove(fromKey, to) {"),
    # the engine runs in this page now
    ("status.textContent='⬤ engine not found — start engine_py.py 8766';", "status.textContent='⬤ engine still loading…';"),
])
print('built', DST)

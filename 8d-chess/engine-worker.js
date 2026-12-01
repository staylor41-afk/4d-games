// 8D Chess — the Python engine (engine_py.py), running in the browser.
// Pyodide runs real Python inside this background worker, so the board keeps drawing while the AI thinks.
// The page sends {id, method, path, body}; this answers {id, code, data} exactly as the engine's HTTP server would.
importScripts('https://cdn.jsdelivr.net/pyodide/v0.27.2/full/pyodide.js');

const BRIDGE = `
import sys, io, json
sys.path.insert(0, '/home/pyodide')
import engine_py

class _Req(engine_py.Handler):
    def __init__(self):            # no socket: we hand it the request ourselves
        pass

def call(method, path, body):
    h = _Req()
    data = (body or '').encode()
    h.path = path
    h.client_address = ('127.0.0.1', 0)
    h.headers = {'Content-Length': str(len(data)), 'Content-Type': 'application/json'}
    h.rfile = io.BytesIO(data)
    out = {}
    def _send(d, code=200):
        out['d'] = d; out['c'] = code
    h._send = _send
    try:
        (h.do_POST if method == 'POST' else h.do_GET)()
    except Exception as e:
        out['d'] = {'ok': False, 'error': str(e)}; out['c'] = 500
    return json.dumps({'code': out.get('c', 404), 'data': out.get('d', {'ok': False, 'error': 'no reply'})})
`;

let py = null, callFn = null, queue = [];
const ready = (async () => {
  postMessage({ status: 'Loading Python…' });
  py = await loadPyodide();
  postMessage({ status: 'Loading the 8D chess engine…' });
  const src = await (await fetch('engine_py.py', { cache: 'no-cache' })).text();
  py.FS.writeFile('/home/pyodide/engine_py.py', src);
  py.runPython(BRIDGE);
  callFn = py.globals.get('call');
  postMessage({ status: 'ready' });
})().catch(e => postMessage({ status: 'error', error: String(e) }));

let busy = false;
async function pump() {
  if (busy) return; busy = true;
  await ready;
  while (queue.length) {
    const m = queue.shift();
    let reply;
    try { reply = JSON.parse(callFn(m.method, m.path, m.body || '')); }
    catch (e) { reply = { code: 500, data: { ok: false, error: String(e) } }; }
    postMessage({ id: m.id, code: reply.code, data: reply.data });
  }
  busy = false;
}
onmessage = e => { queue.push(e.data); pump(); };

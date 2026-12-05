// Shared shell. All calls are serialized; child modules receive public data only.
import { renderCase } from './case.js';
import { renderInterrogation } from './interrogation.js';
let view = null, busy = false;
const notice = document.querySelector('#notice');
async function request(path, body) {
  if (busy) return;
  busy = true; notice.textContent = 'Working…';
  try {
    const r = await fetch(path, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body || {})});
    const data = await r.json();
    if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed');
    view = data.view || data; notice.textContent = ''; render();
    return view;
  } catch (e) { notice.textContent = e.message; }
  finally { busy = false; }
}
function action(name, body) { return request(`/api/sessions/${encodeURIComponent(view.session_id)}/${name}`,body); }
function render(){renderCase(document.querySelector('#case'),view,action);renderInterrogation(document.querySelector('#interrogation'),view,action);}
document.querySelector('#starter').onclick=()=>request('/api/sessions');
document.querySelector('#generated').onclick=()=>request('/api/sessions/generated');
render();

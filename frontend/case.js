// Lane A owns exploration/evidence/puzzle/result UX. Baseline uses safe text nodes.
const labels={display_case:'Inspect display case',catalog_card:'Read catalog card',private_letter:'Read private letter',access_register:'Read register',safe:'Inspect safe'};
function node(tag,text){const n=document.createElement(tag);n.textContent=text;return n;}
function button(label,fn){const b=node('button',label);b.onclick=fn;return b;}
export function renderCase(el,v,action){
 el.replaceChildren();if(!v){el.append(node('p','Start an investigation.'));return;}
 el.append(node('h2',v.title),node('p',v.briefing));
 if(v.result){el.append(node('h3',v.result.correct?'Case solved':'Case closed: incorrect accusation'),node('p',v.result.reconstruction));return;}
 const room=v.rooms.find(r=>r.id===v.current_room);
 const nav=node('nav','');v.rooms.forEach(r=>nav.append(button(r.name,()=>action('move',{room_id:r.id}))));el.append(nav,node('h3',room.name),node('p',room.description));
 room.objects.forEach(id=>el.append(button(labels[id]||id,()=>action('inspect',{object_id:id}))));
 if(room.id==='study'&&!v.safe_unlocked){const code=document.createElement('input');code.placeholder='3-digit code';code.maxLength=3;el.append(code,button('Unlock safe',()=>action('unlock',{code:code.value})));}
 el.append(node('h3','Evidence board'));
 v.evidence.forEach(e=>{const a=node('article','');a.append(node('strong',e.title),node('p',e.text));el.append(a);});
 el.append(node('h3','Accusation'));const s=document.createElement('select');v.characters.forEach(c=>{const o=node('option',c.name);o.value=c.id;s.append(o);});el.append(s,button('Accuse using collected evidence',()=>action('accuse',{suspect_id:s.value,evidence_ids:v.evidence.map(e=>e.id)})));
}

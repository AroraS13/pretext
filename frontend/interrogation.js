// Lane B owns this component. Build real suspect interaction and evidence selection.
export function renderInterrogation(el,view,action){
  el.replaceChildren();const h=document.createElement('h2');h.textContent='Interrogation';el.append(h);
  const p=document.createElement('p');p.textContent=view?'Agent integration pending.':'Start a case to interview suspects.';el.append(p);
}

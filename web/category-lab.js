let report, selected='forest-angel', profile='square', kind='all';
const el=id=>document.getElementById(id);
const labels={square:'Square'};
function allItems(){return [...(report.collections||[]),...report.categories]}
function list(){
 const q=el('search').value.toLowerCase();el('categories').replaceChildren();
 for(const c of allItems().filter(c=>(kind==='all'||c.kind===kind)&&`${c.label} ${c.title_vi}`.toLowerCase().includes(q))){
  const b=document.createElement('button');b.setAttribute('aria-pressed',String(c.id===selected));
  const dot=document.createElement('i');dot.style.setProperty('--swatch',c.header_colour||'#728b73');
  const text=document.createElement('span');text.textContent=c.label;const small=document.createElement('small');small.textContent=c.kind==='production'?'REAL COLLECTION · '+c.title_vi:'EXAMPLE · '+c.title_vi;text.append(small);b.append(dot,text);
  b.onclick=()=>{selected=c.id;list();show()};el('categories').append(b);
 }
}
function show(){
 const c=allItems().find(c=>c.id===selected),real=c.kind==='production',e=c.exports.find(e=>e.profile===profile);
 el('title').textContent=c.label;el('kind').textContent=real?'Real collection · '+(c.status==='released'?'handed to Drive':c.status):'Layout example';
 el('badge').textContent=real?'REAL PERFUMES · SOURCE-BACKED CATEGORY':'LAYOUT EXAMPLE · SAMPLE BOTTLES';
 el('formats').replaceChildren();for(const p of report.profiles){const b=document.createElement('button');b.textContent=labels[p]||p;b.setAttribute('aria-pressed',String(p===profile));b.onclick=()=>{profile=p;show()};el('formats').append(b)}
 const count=e.bounds?.length||8;const split=e.layout_kind==='artwork-left-perfume-list-r1';
 const url='/category-preview?file='+encodeURIComponent(e.path)+'&v='+encodeURIComponent(e.sha256);el('preview').src=url;el('preview').alt=real?count+' perfumes in the '+c.label+' collection':count+'-bottle composition test';el('download').href=url;el('download').download=e.path.split('/').pop();
 const originalArt=c.mood_images?.some(m=>m.source_type==='ai_generated_artwork');
 const centre=originalArt?'1 original artwork':e.center_mode==='symbol'?'1 cached symbol':e.center_mode==='single_photo'?'1 photograph':'4 mood images';
 el('evidence').replaceChildren();el('evidence').append(document.createTextNode(count+' bottles · '+(split?'artwork left / perfume list right':centre)+' · '+e.size.join(' × ')+' · '+(real?c.question:'layout checks passed')+'. '));
 if(!real&&/^https:\/\//.test(c.source_url||'')&&Number.isFinite(c.observed_likes_approx)){const a=document.createElement('a');a.href=c.source_url;a.target='_blank';a.rel='noopener noreferrer';a.textContent='Source carousel · ≈'+c.observed_likes_approx.toLocaleString()+' likes';el('evidence').append(a)}
 el('explanation').textContent=real?(c.explicit_batch?'This five-element series was selected after assessing '+(report.matched_candidate_count||0)+' perfumes across the entire Posting Schedule. It is an explicitly requested launch batch. ':'A real selection from the reusable bottle library. ')+'Different themes answering this question share one Drive folder. Future scheduled production remains one real collection per week across all series; revisions do not count again. Upload status records desktop handoff; Google Drive finishes synchronization.':(split?'Default six-perfume layout; the original eight-perfume renderer remains available. ':'')+'Random sample bottles test the layout, not fragrance recommendations. Zodiac and five-element themes are editorial interpretations. One weekly production allowance is shared across every collection type; examples do not count. '+(c.culture||'')+(originalArt?' Original AI artwork, cached for reuse.':c.artwork_status==='pending_replacement'?' Artwork replacement pending.':'');
}
fetch('/api/category-lab').then(r=>{if(!r.ok)throw Error('Collection report is not ready');return r.json()}).then(r=>{
 report=r;const requested=new URLSearchParams(location.search).get('theme');if(requested&&allItems().some(c=>c.id===requested))selected=requested;else if(r.collections?.length)selected=r.collections[r.collections.length-1].id;
 el('summary').textContent=(r.bottle_count||0)+' bottles · '+(r.collections?.length||0)+' real collection · '+r.categories.length+' examples';
 el('search').oninput=list;document.querySelectorAll('[data-kind]').forEach(b=>b.onclick=()=>{kind=b.dataset.kind;document.querySelectorAll('[data-kind]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));list()});list();show();
}).catch(e=>el('summary').textContent=e.message);

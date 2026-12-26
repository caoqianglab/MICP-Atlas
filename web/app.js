'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;");
function fmt(x,n=3){
 if(x==null||!Number.isFinite(x))return '—';
 if(x===0)return '0';
 if(Math.abs(x)>=1e6||Math.abs(x)<Math.max(.001,10**(-n)))return Number(x.toPrecision(Math.max(n,4))).toExponential();
 return x.toLocaleString('en-US',{maximumFractionDigits:n});
}
// Measurements are shown separately from rounded analytical summaries.
function measurement(x,digits=17){
 if(x==null)return '—';
 if(x!==0&&Math.abs(x)<.001)return Number(x.toPrecision(digits)).toExponential();
 return x.toLocaleString('en-US',{maximumSignificantDigits:digits});
}

const uniq=xs=>[...new Set(xs)],count=(xs,fn)=>xs.filter(fn).length;

const iconPaths={
 flag:'M5 22V3L12 2L18 5L21 4V15L17 16L11 13L5 14',
 exercise:'M3 4H21V20H3Z M3 10H21M9 4V20M12 14L14 16L18 12',
 scales:'M2 21H22M4 18V12H7V18M10 18V8H13V18M16 18V3H19V18',
 overview:'M3 3H10V10H3Z M14 3H21V10H14Z M3 14H10V21H3Z M14 14H21V21H14Z',
 library:'M3 4H8V20H3Z M10 4H14V20H10Z M16 5L20 4L23 19L19 20Z',
 compare:'M8 4V20M16 4V20M2 8H13M10 5L13 8 10 11M22 16H11M14 13L11 16 14 19',
 validation:'M3 3V21H22M6 16L11 11L15 14L21 6M17 6H21V10',
 uniformity:'M12 2L22 7L12 12L2 7Z M2 12L12 17L22 12M2 17L12 22L22 17',
 impact:'M5 19C-1 6 16 9 21 3C22 17 14 23 5 19ZM2 22L16 10M9 16V12M11 14H16',
 registry:'M5 2H15L20 7V22H5Z M14 2V8H20M8 12H16M8 16H16',
 review:'M12 2L21 6V11Q21 18 12 22Q3 18 3 11V6ZM8 12L11 15L16 9',
 roles:'M8 12A4 4 0 1 0 8 4A4 4 0 1 0 8 12 M1 21Q1 14 8 14Q15 14 15 21M15 4Q22 8 15 12M17 14Q23 15 23 21',
 methods:'M12 6Q7 2 2 4V19Q7 17 12 21Q17 17 22 19V4Q17 2 12 6V21',
 export:'M4 14V21H20V14M12 2V16M7 11L12 16L17 11',
 import:'M4 14V21H20V14M12 16V2M7 7L12 2L17 7',
 close:'M5 5L19 19M19 5L5 19', menu:'M2 5H22M2 12H22M2 19H22',
 exit:'M10 3H3V21H10M8 12H22M17 7L22 12L17 17',
 arrow:'M3 12H21M15 6L21 12L15 18', refresh:'M21 11A9 9 0 1 0 19 18M21 4V11H14',
 link:'M14 3H21V10M21 3L10 14M11 6H4V20H18V13',
 plus:'M12 3V21M3 12H21', back:'M21 12H3M9 6L3 12L9 18'
};
const ic=k=>iconPaths[k]?`<svg aria-hidden="true" viewBox="0 0 24 24" class="icon"><path d="${iconPaths[k]}"/></svg>`:'';
const btn=(a,text,icon='',cls='',val='')=>`<button type="button" class="${cls}" data-act="${a}" data-val="${esc(val)}">${ic(icon)}${text}</button>`;
const ib=(a,i,title,v='')=>`<button type="button" class="iconbtn" data-act="${a}" data-val="${esc(v)}" title="${title}" aria-label="${title}">${ic(i)}</button>`;

const hero=(k,t,p,art=false)=>`<div class="hero"><div><div class="eyebrow">${k}</div><h1>${t}</h1><p>${p}</p></div>${art?'<img src="crystal.svg" alt="">':''}</div>`;
const metrics=items=>`<section class="metrics">${items.map(([k,v,s])=>`<div class="metric"><div class="eyebrow">${k}</div><strong>${v}</strong><span>${s}</span></div>`).join('')}</section>`;
const table=(headers,rows)=>`<div class="scroll"><table><thead><tr>${headers.map(h=>'<th>'+h+'</th>').join('')}</tr></thead><tbody>${rows.join('')||`<tr><td colspan="${headers.length}">No matching records. Try another filter.</td></tr>`}</tbody></table></div>`;
const tr=(cols,id='')=>`<tr ${id?'data-act="details" data-val="'+esc(id)+'"':''}>${cols.map(x=>'<td>'+x+'</td>').join('')}</tr>`;
const option=(v,k=v,selected=false)=>`<option value="${esc(v)}" ${selected?'selected':''}>${esc(k)}</option>`;
const select=(id,vs,value,all='')=>`<select id="${id}">${all?option('',all):''}${vs.map(x=>Array.isArray(x)?option(x[0],x[1],x[0]===value):option(x,x,x===value)).join('')}</select>`;

function dismissMenu(restore=false){
 if(exiting||!$('#shell'))return;
 const wasOpen=document.body.classList.contains('menu');
 document.body.classList.remove('menu');
 $('#shell').inert=false;
 const trigger=$('#bar [data-act=menu]');
 trigger?.setAttribute('aria-expanded','false');
 if(restore&&wasOpen)trigger?.focus();
}
function toggleMenu(){
 if(document.body.classList.contains('menu'))return dismissMenu(true);
 document.body.classList.add('menu');
 $('#bar [data-act=menu]').setAttribute('aria-expanded','true');
 $('#shell').inert=true;
 $('#sidebar .selected')?.focus();
}
matchMedia('(max-width:880px)').addEventListener('change',()=>dismissMenu());

const pages={home:'Project overview',projects:'My projects',literature:'Literature',library:'Measurements',notes:'Project notes',screening:'Flagged evidence',groups:'Study summaries',pairs:'Paired outcomes',compare:'Compare records',scales:'Scale & impact',registry:'Number audit',review:'Review & history',methods:'Methods & roles'};
const symbols={home:'overview',projects:'exercise',literature:'methods',library:'library',notes:'registry',screening:'flag',groups:'validation',pairs:'uniformity',compare:'compare',scales:'scales',registry:'registry',review:'review',methods:'roles'};
const categories=[['Workspace',['home','projects','literature','library','notes']],['Analysis',['screening','groups','pairs','compare','scales']],['Integrity',['registry','review','methods']]];
let state,P,A,busy=false,stale=false,exiting=false,page='home',timer,upload=null,uploadSeq=0,jobPoll=0;
let byID=new Map(),sourceMap=new Map(),filtered=[],accepted=[],selection=[],pairKey='',chartPage=0,question='',view={},claim='',checked='',draft=null,noteSaved='',roleIndex=0,reviewDraft={},compareRun=0;
const badge=s=>`<span class="badge">${esc(s)}</span>`;
const call=(op,data={})=>request('action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,project:P?.id||'',revision:P?.revision||0,...data})});
const nav=(k,label=pages[k])=>`<a class="nav ${k===page?'selected':''}" href="#${k}" ${k===page?'aria-current="page"':''}>${ic(symbols[k])}${esc(label)}</a>`;
const link=(href,label)=>/^https:\/\/[^\s]+$/i.test(href||'')?`<a target="_blank" rel="noreferrer noopener" href="${esc(href)}">${esc(label)} ${ic('link')}</a>`:esc(label);
const doi=d=>d?link('https://doi.org/'+encodeURI(d),d):'';
const section=(title,content,tools='')=>`<section class="box stack"><div class="topline"><h2>${esc(title)}</h2>${tools}</div>${content}</section>`;
const empty=(title,msg,action='')=>`<section class="box empty stack"><h2>${esc(title)}</h2><p>${esc(msg)}</p><div class="actions">${action}</div></section>`;
const goLink=(k,t=pages[k],cls='')=>`<a class="btn ${cls}" href="#${k}">${esc(t)} ${ic('arrow')}</a>`;
const running=()=>state?.job?.status==='running';
const clearFilters=()=>({search:'',metric:'',status:'',source:'',source_id:'',ids:null,scale:'',check:'',p:0,sort:'',dir:1});
const dateStr=s=>s&&Number.isFinite(Date.parse(s))?new Date(s).toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short'}):String(s||'');
function saveFile(name,text,type='text/plain;charset=utf-8'){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
}
async function request(path,opts={}){
 let res;
 try{res=await fetch(path,{cache:'no-store',...opts,signal:AbortSignal.timeout(90000)})}
 catch{throw Error('The local service could not be reached. Reopen Start MICP Atlas.cmd and refresh the page.')}
 if(!res.ok){let result=await res.json().catch(()=>({}));if(res.status===409){stale=true;statusBar()}throw Error(result.error||result.message||'The action failed. Check the active project.')}
 return path.startsWith('bundle?')?res.blob():res.json();
}
function toast(text){
 if(exiting)return;
 clearTimeout(timer);let t=$('#toast');t.textContent=text;t.hidden=false;
 ($('#drawer').open?$('#drawer'):document.body).append(t);
 timer=setTimeout(()=>t.hidden=true,6500);
}
function dialog(title,content){
 const d=$('#drawer');if(d.contains($('#toast')))document.body.append($('#toast'));$('#toast').hidden=true;
 d.innerHTML=`<div class="modalhead"><h2 id="dialog-title">${esc(title)}</h2>${ib('close','close','Close')}</div><div class="stack">${content}<div id="dialog-error" class="note" role="alert" hidden></div></div>`;
 if(!d.open)d.showModal();else d.querySelector('button')?.focus({preventScroll:true});
 d.scrollTop=0;
}
function closeDialog(){
 const d=$('#drawer');if(!d?.open)return;
 if(d.contains($('#toast')))document.body.append($('#toast'));
 d.close();$('#toast').hidden=true;d.replaceChildren();upload=null;uploadSeq++;
}
function errorNotice(err){
 if(exiting)return;
 const n=$('#drawer[open] #dialog-error')||$('#action-error');
 if(n){n.textContent=err.message||String(err);n.hidden=false;n.scrollIntoView({block:'nearest'})}
 else toast(err.message||String(err));
}
function adopt(next){
 const change=next.project?.id!==P?.id;
 if(change){checked='';view={};pairKey='';chartPage=0;selection=[];draft=null;noteSaved='';claim='';question='';reviewDraft={}}
 if(next.analysis?.digest!==A?.digest){claim=checked='';if(!change){view.offsets={};view.groupMetric='';view.groupSearch='';pairKey='';chartPage=0;view.library=null}}
 if(state?.review_digest!==next.review_digest)reviewDraft={};
 state=next;P=next.project;A=next.analysis;stale=false;
 byID=new Map((P?.rows||[]).map(r=>[r.id,r]));
 sourceMap=new Map((P?.sources||[]).map(s=>[s.id,s]));
 installScreen(A,change);accepted=(P?.rows||[]).filter(eligible);
 selection=selection.map(id=>eligible(byID.get(id))?id:'');
 if(!selection[0])selection[0]=accepted.find(r=>r.id!==selection[1])?.id||accepted[0]?.id||'';
 if(!selection[1])selection[1]=accepted.find(r=>r.id!==selection[0])?.id||'';
 if(P&&draft===null){draft=P.notes||'';noteSaved=draft}
}
function statusBar(){
 const box=$('#status');if(!box)return;
 const content=[state?.version&&state.version!=='2.1.1'?'An earlier session is active. Save your work and choose Exit workbench. Start MICP Atlas again to use the updated analysis.':'',state?.warning?esc(state.warning):'',stale?`<div class="topline">The project has changed or the service was interrupted. ${btn('refresh','Refresh workspace','refresh','small')}</div>`:'',
 running()?`<div class="topline"><span class="progress">${esc(state.job.message||'Searching public indexes…')}</span>${btn('cancel','Cancel search','','small')}</div>`:''].filter(Boolean);
 box.hidden=!content.length;box.innerHTML=content.join('');
}
let checking=false;
async function heartbeat(){
 if(!state||exiting||checking||busy)return;
 const previous=state;checking=true;
 try{
  let r=await request('alive');if(busy||previous!==state||exiting)return;
  if(running()&&r.project===P.id){
   if(r.job?.status==='running'){state.job=r.job;statusBar();return}
   const result=await request('state');
   if(busy||previous!==state||exiting)return;
   if(result.project?.id!==P.id){stale=true;return}
   adopt(result);if(!$('#drawer')?.open&&page==='literature')go('literature');
   else if(page==='notes'){
    if(view.q==null&&$('#project-q'))$('#project-q').value=P.question;
    if(view.name==null&&$('#project-name'))$('#project-name').value=P.name;
    if($('#draft-state'))$('#draft-state').textContent=unsaved()?'Unsaved changes':'Saved in this project';
   }
   else if(!$('#drawer')?.open){render();toast('Search finished. Open Literature to inspect the results.')}
   return;
  }
  stale=(r.project||'')!==(P?.id||'')||Number(r.revision||0)!==(P?.revision||0);
 }catch{stale=true}
 finally{checking=false;if(!exiting)statusBar()}
}
function frame(){
 const has=!!P;
 const item=(k)=>nav(k,!has&&k==='home'?'Start a project':pages[k]+(k==='screening'&&flaggedPapers.length?' · '+flaggedPapers.length:''));
 $('#sidebar').innerHTML=`<div class="topline"><a class="brand" href="#home"><img alt="" src="mark.svg"><div><b>MICP Atlas</b><br><span>Research workbench</span></div></a>${btn('menu','Close','close','mobileonly plain')}</div>`+
 (has?categories:[['Workspace',['home','projects']],['Guide',['methods']]]).map(([k,ks])=>`<div class="group-label">${k}</div>${ks.filter(k=>k!=='screening'||A?.screening).map(item).join('')}`).join('')+
 `<div class="sidebarfoot"><div class="seal"><i class="dot"></i><small>Local session · v${esc(state.version)}</small></div></div>`;
 $('#bar').innerHTML=`<div class="crumb">${btn('menu','Menu','menu','compact')}<span class="widecrumb">MICP Atlas &nbsp; / </span>${!has&&page==='home'?'Start a project':pages[page]}</div>
 <div class="actions">${has?btn('new','New project','plus'):''}${btn('import','Import data','import')}${has?btn('export','Export','export','primary'):''}${ib('exit','exit','Exit workbench')}</div>`;
 $('#bar [data-act=menu]').setAttribute('aria-controls','sidebar');
 statusBar();
}
function go(k,scroll=true){
 const href='#'+k;if(location.hash!==href)history.pushState(null,'',href);
 render(scroll);
}
function render(top=false){
 if(exiting)return;
 const key=location.hash.slice(1);
 page=Object.hasOwn(pages,key)&&(key!=='screening'||A?.screening)&&(P||['home','methods','projects'].includes(key))?key:'home';
 dismissMenu();frame();
 document.title=(page==='home'&&!P?'Start a project':pages[page])+' · MICP Atlas';
 $('#main').innerHTML=`<div id="action-error" role="alert" class="note" hidden></div>`+
 ({home:P?overview:start,projects,methods,library,literature,screening,groups,pairs,compare,scales,registry,review,notes})[page]();
 if(P&&flaggedPapers.length&&['literature','library','groups','compare','pairs','scales','registry','review'].includes(page)){
  $('#main .hero')?.insertAdjacentHTML('afterend',screenSummary());
 }
 if(page==='screening'&&$('#screen-table'))screenTable();
 if(page==='library')refreshLibrary();
 if(page==='compare'&&accepted.length>=2)void updateCompare();
 if(page==='registry'&&$('#keys'))refreshKeys();
 if(page==='literature')refreshSources();
 if(page==='groups'&&$('#group-table'))refreshGroups();
 if(top)window.scrollTo(0,0);
}
function pageControls(tag,offset,size,total){
 return `<div class="topline"><span>${total?offset+1:0}–${Math.min(total,offset+size)} of ${total}</span><div class="actions">
 <button data-act="step" data-val="${tag},-1" ${offset?'':'disabled'}>Previous</button><button data-act="step" data-val="${tag},1" ${offset+size<total?'':'disabled'}>Next</button></div></div>`;
}
function paged(tag,items,fn,size=18){
 view.offsets??={};
 const slot=view.offsets[tag]=Math.max(0,Math.min(view.offsets[tag]||0,Math.ceil(items.length/size)-1));
 return fn(items.slice(slot*size,(slot+1)*size))+pageControls(tag,slot*size,size,items.length);
}
function warningBlock(list){
 const items=uniq((list||[]).filter(x=>typeof x==='string'&&x.trim()));
 return items.length?`<details class="note" open><summary>Review notes · ${items.length}</summary>${items.map(t=>'<p>'+esc(t)+'</p>').join('')}</details>`:'';
}

const accessTypes=['Open full text','Abstract only','Metadata only'];
const field=(id,label,val='',length=200,placeholder='')=>`<label>${esc(label)}<input id="${id}" maxlength="${length}" value="${esc(val)}" placeholder="${esc(placeholder)}"></label>`;
const area=(id,label,val='',limit=1000,n=4,hint='')=>`<label>${esc(label)}<textarea id="${id}" maxlength="${limit}" rows="${n}" placeholder="${esc(hint)}">${esc(val)}</textarea></label>`;
function ask(append=false){
 return `<div class="stack ask">${area('question','Research question',question,1000,4,'Describe the outcome, material or comparison you want to investigate.')}
 <div class="topline"><span class="small">English and common Chinese research terms</span>${btn('search',append?'Find more literature':'Find literature','arrow','primary')}</div>
 <p class="small line">Only search terms and publication identifiers go to public indexes. Your files and notes stay on this computer.</p></div>`;
}
function uploadTarget(prefix=""){
 return `<div class="drop" id="${prefix}drop">${ic('import')}<h3>Drop a data file here</h3><span class="small">UTF-8 CSV or TSV · Up to 5 MB</span>
 ${btn('choose','Choose a file','','')}<input hidden type="file" id="${prefix}file" accept=".csv,.tsv,.txt,text/csv"></div>
 <div class="topline"><span class="small">Required columns<br>metric, value, unit</span><a download class="btn small" href="template">Blank template ${ic('export')}</a></div>`;
}
function start(){
 return hero('Microbially induced carbonate precipitation','Start a research project','Begin with one research question or bring your own measurements. Each project has a separate evidence trail.',true)+
 `<div class="grid start-grid"><section class="box stack"><div class="chapter">${ic('methods')}<h2>Explore the literature</h2></div>${ask()}</section>
 <section class="box stack"><div class="chapter">${ic('import')}<h2>Use your data</h2></div>${uploadTarget()}</section></div>
 <div class="topline strip"><p>MICP studies benefit from additional source, unit and scale checks. Other fields can use the general evidence and analysis tools.</p>${goLink('methods','How it works')}</div>
 <div class="actions">${btn('blank','Create an empty project','plus','plain link')}${btn('restore','Restore project','refresh','plain link')}</div>`+
 (state.projects.length?projectList(4):'');
}
function projectList(limit=0){
 const ps=limit?state.projects.slice(0,limit):state.projects;
 return section(limit?'Recent work':'Saved locally',ps.length?ps.map(p=>`<div class="project-row"><div><h3>${esc(p.name)}</h3><p class="small">${esc(dateStr(p.updated))} · ${p.sources} publications · ${p.rows} measurements</p></div>${btn('switch',p.id===P?.id?'Current project':'Open','arrow','',p.id)}</div>`).join(''):'<p>Your projects will appear here after your first search, import or saved entry.</p>',limit?goLink('projects','All projects'):'');
}
function projects(){
 return hero('Workspace','My projects','Open a project on this computer or restore project.json from an exported ZIP. A new project keeps earlier work intact.')+
 `<div class="actions">${P?btn('new','Start a project','plus','primary'):goLink('home','Start a project','primary')}${btn('blank','Create empty project','plus')}${btn('restore','Restore project','refresh')}</div>`+projectList();
}
function startImport(){
 dialog('Import measurements',`<p>Choose a table or paste cells copied from a spreadsheet. Use one measurement per row and include the header.</p>${uploadTarget("modal-")}
 <details><summary>Paste a table</summary><div class="stack">${area('pasted','Tab or comma separated text','',5000000,5)}${btn('paste','Check pasted rows')}</div></details>
 <p class="small">Add label to link outcomes from the same sample. Add study title or DOI, product, scale, basis and locator to preserve comparability. Imports default to Included. Flagged sources stay out of analysis until you choose to include them.</p><div class="stack" aria-live="polite" id="preview"></div>`);
}
async function preview(raw,name){
 if(!$('#preview'))startImport();
 const node=$('#preview'), seq=++uploadSeq;
 node.textContent='Checking the entire table…';upload=null;
 try{
  if(raw instanceof File&&raw.size>5000000)throw Error('The selected file exceeds 5 MB.');
  let csv=typeof raw==='string'?raw:await decode(raw);
  if(!node.isConnected||seq!==uploadSeq)return;
  const result=await call('preview',{csv});
  if(!node.isConnected||seq!==uploadSeq)return;
  upload={csv,name};
  node.innerHTML=`<div class="line"><h3>${result.count} measurements ready</h3><p class="small">Preview · first ${result.rows.length} rows</p></div>${table(['Outcome','Value','Unit','Status'],result.rows.map(r=>tr([r.metric,r.value,r.unit,r.status].map(esc))))}
  ${P?`<label>Destination${select('destination',[['append','Add to this project'],['new','Create a new project']],'append')}</label>`:''}
  <div id="import-info" class="stack" ${P?'hidden':''}>${field('import-name','Project name',name.replace(/\.[^.]+$/,'').slice(0,200))}${area('import-question','Research question (optional)',question,1000,2)}</div>
  ${btn('commit','Import measurements','import','primary')}`;
  node.scrollIntoView({block:'nearest'});
 }catch(err){if(node.isConnected&&seq===uploadSeq)node.innerHTML='<div class="note">'+esc(err.message)+'</div>'}
}
async function decode(file){
 try{return new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer())}
 catch{throw Error('Save the file with UTF-8 encoding and try again.')}
}
function overview(){
 const tools=`<div class="actions">${btn('more','Find literature','methods','primary')}${btn('add','Add measurement','plus')}${goLink('notes','Edit project')}</div>`;
 const n=A.included;
 const heading=hero('Current project',esc(P.name),esc(P.question&&P.question!==P.name?P.question:'Local project · Last saved '+dateStr(P.updated)),true);
 const counts=metrics([['Literature',P.sources.length,'Publications found'],['Review',A.pending,'Awaiting a decision'],['Evidence',n,'Included measurements'],['Analysis',A.groups.length,'Summary groups']]);
 if(!P.rows.length&&!P.sources.length)return heading+tools+empty('This project is ready','Search for public evidence, import a table or record a measurement. Analysis will appear once you include evidence.',btn('import','Import data','import'))+warningBlock(P.warnings);
 let stats=new Map();
 for(const r of accepted)stats.set(r.metric,(stats.get(r.metric)||0)+1);
 const top=[...stats].sort((a,b)=>b[1]-a[1]).slice(0,9);
 const countsPanel=n?section('Included outcomes',`<div class="bars">${top.map(([m,v])=>`<button class="bar" data-act="metric" data-val="${esc(m)}"><span>${esc(m)}</span><span class="rail"><i style="width:${100*v/n}%"></i></span><span>${v}</span></button>`).join('')}</div><p class="small">Lengths show shares of included rows. Repeated observations can come from the same study.</p>`,goLink('groups','Summaries')):
 A.withheld?empty('Measurements on hold','Review the reasons for each flagged source before adding its measurements to the analysis.',goLink('screening','Review sources','primary')):empty('Measurements await review','Review each candidate against its source before including it in summaries and comparisons.',pendingButton());
 const checks=Object.values(A.checks||{});const flagged=checks.filter(c=>c.level==='Check').length;
 return heading+tools+counts+screenSummary()+`<div class="grid">${countsPanel}${section('Review priorities',`<p>${A.pending?esc(A.pending)+' candidate values need a decision.':'No measurements are awaiting a decision.'}</p>
 <div>${A.pending?pendingButton():goLink('library','Inspect measurements')}</div>
 <div class="line"><p>${flagged?flagged+' measurements need a closer look at units or values.':'Review source boundaries and reporting units before interpretation.'}</p></div>
 <div>${flagged?btn('flagged','Inspect flags','arrow'):goLink('scales','Scale & impact')}</div>`)}</div>`+
 warningBlock([...(P.warnings||[]),...A.warnings])+
 section('Evidence trail',`<div class="actions">${goLink('literature','Publications')}${A.screening?goLink('screening'):''}${goLink('review','History')}${goLink('registry','Audit a claim')}</div><p class="small key">Current analysis · ${esc(A.digest)}</p>`);
}
function pendingButton(){return A.pending?btn('pending','Review candidates','review','primary'):goLink('library','Measurements')}
function literature(){
 const meta=P.retrieval||{},job=state.job;
 const notices=job&&!running()?`<div class="note">${esc(job.message)}</div>`:'';
 const intro=hero('Discovery','Literature','Check the exact source of each measurement. Open text, public abstracts and citation-only results are listed separately.')+
 `${meta.question?`<p class="query-line"><strong>Latest question</strong> · ${esc(meta.question)}</p>`:P.question?`<p class="query-line">${esc(P.question)}</p>`:''}<div class="actions">${btn('more','Search this topic','methods','primary')}${P.rows.length?pendingButton():''}</div>`+notices;
 const history=P.searches?.length?`<details class="box"><summary>Search history · ${P.searches.length}</summary>${P.searches.slice().reverse().map(h=>`<div class="source"><h3>${esc(h.question)}</h3><p>${esc([h.index,h.strategy,h.searched_at].filter(Boolean).join(' · '))}</p><p>${esc(h.query)}</p><p>${esc([h.screened!=null?h.screened+' records screened':'',h.retrieved!=null?h.retrieved+' open texts read':''].filter(Boolean).join(' · '))}</p>${warningBlock(h.warnings)}</div>`).join('')}</details>`:'';
 return intro+history+warningBlock(P.warnings)+(P.sources.length?metrics([...accessTypes.map(t=>[t,count(P.sources,s=>s.access===t),'Publications']),['To review',A.pending,'Candidate values']])+
 section('Retrieved publications',`<div class="filter"><label class="wide">Search titles, text or identifiers<input id="source-search" value="${esc(view.sourceSearch||'')}"></label><label>Available text${select('source-access',accessTypes,view.access,'All types')}</label></div><div id="sources" class="stack"></div>`):empty(running()?'Retrieval in progress':'No publications in this project',running()?'Results will appear automatically. You can cancel the search above.':'Try a more specific term, or import a table if the literature index is unavailable.'));
}
function refreshSources(){
 if(!$('#sources'))return;
 const term=(view.sourceSearch||'').trim().toLowerCase();
 const list=P.sources.filter(s=>(!view.access||s.access===view.access)&&[s.title,s.excerpt,s.doi,s.id,s.year].join(' ').toLowerCase().includes(term));
 const size=new Map();for(let r of P.rows)size.set(r.source_id,(size.get(r.source_id)||0)+1);
 $('#sources').innerHTML=paged('sources',list,ss=>ss.map(s=>`<article class="source stack">
 <div class="topline"><span class="eyebrow">${esc([s.id,s.year,s.provider].filter(Boolean).join(' · '))}</span>${badge(s.access)}</div>
 <h3>${esc(s.title)}</h3>${s.excerpt?`<p class="extract">${esc(s.excerpt)}</p>`:'<p>No extract available. Only bibliographic details were retrieved.</p>'}
 <p>${esc([s.locator,s.license].filter(Boolean).join(' · '))}</p><div class="actions">${s.url?link(s.url,'View source'):''}${doi(s.doi)}</div>
 <div class="actions">${size.has(s.id)?btn('source-rows','Inspect measurements ('+size.get(s.id)+')','arrow','',s.id):'<small>No measured values identified.</small>'}${btn('capture','Record a value','plus','plain link',s.id)}</div>${paperFacts(sourcePaper.get(s.id))}</article>`).join('')||'<p>No matching publications.</p>',8);
}

function library(){
 const q=view.library??=clearFilters();
 const filters=[['status','Row decision',['Pending','Included','Excluded']],['analysis','Analysis',['Withheld','Included','Pending','Excluded']],['source','Origin'],['metric','Outcome'],['scale','Scale'],['check','Reference check',uniq(Object.values(A.checks).map(x=>x.level))]];
 return hero('Evidence review','Measurements','Review retrieved values against their sources. Analysis uses included rows from eligible sources. Withheld rows keep their individual review decisions.')+
 `<div class="actions">${btn('add','Add measurement','plus','primary')}${btn('import','Import table','import')}${A.pending?pendingButton():''}</div>`+
 section('Project records',`${q.status==='Pending'&&A.pending?'<p class="note">Open a row to check its reported value, units and source passage. Use Edit to supply missing context before including the record.</p>':''}<div class="filter"><label class="wide">Search measurements<input id="find-row" placeholder="Label, title, DOI or term" value="${esc(q.search)}"></label>${filters.map(([k,t,vs])=>`<label>${t}${select('filter-'+k,vs||uniq(P.rows.map(r=>r[k]).filter(Boolean)).sort(),q[k],'All')}</label>`).join('')}</div>
 ${q.source_id?`<p class="note">Publication · ${esc(sourceMap.get(q.source_id)?.title)}</p>`:''}
 ${q.ids?`<p class="note">Selection · ${esc(q.subtitle||'Linked records')}</p>`:''}
 <div class="topline"><span id="nrows"></span><div class="actions">${btn('reset','Reset filters','refresh','plain small')}${btn('csv','Filtered CSV','export','small')}</div></div>
 <div id="tableArea" class="stack"></div>`);
}
function openRows(q){
 view.library={...clearFilters(),...q};view.offsets??={};view.offsets.records=0;go('library');
}
function refreshLibrary(){
 const q=view.library;const words=q.search.toLowerCase().normalize('NFC').trim().split(/\s+/);
 filtered=P.rows.filter(r=>(!q.analysis||analysisStatus(r)===q.analysis)&&(!q.ids||q.ids.has(r.id))&&(!q.check||A.checks[r.id]?.level===q.check)&&['scale','metric','source','source_id','status'].every(k=>!q[k]||r[k]===q[k])&&(!q.search||words.every(w=>Object.values(r).join(' ').toLowerCase().normalize('NFC').includes(w))));
 if(q.sort)filtered.sort((a,b)=>q.dir*(q.sort==='normalized'?a.normalized-b.normalized:String(a[q.sort]).localeCompare(b[q.sort],'en',{numeric:true})));
 $('#nrows').textContent=filtered.length+' of '+P.rows.length+' measurements';
 const heads=[['id','ID'],['metric','Outcome'],['normalized','Value'],['scale','Scale'],['source','Origin'],['status','Decision']].map(([k,t])=>btn('sort',t+(q.sort===k?(q.dir>0?' ↑':' ↓'):''),'','plain',k));
 $('#tableArea').innerHTML=paged('records',filtered,rows=>table([...heads,'Review'],rows.map(r=>tr([
 btn('details',esc(r.id),'','link keep',r.id),esc(r.metric)+'<br><small>'+esc((r.label||r.product||r.locator).slice(0,75))+'</small>',esc(r.value+' '+r.unit),esc(r.scale||'—'),esc(r.source)+'<br><small>'+esc(r.source_id||r.year||'')+'</small>',badge(r.status)+(eligible(r)?'':analysisStatus(r)==='Withheld'?'<br><small>Withheld</small>':''),btn('details',A.checks[r.id]?.level==='Check'?'Check value':'Inspect','arrow','plain link',r.id)],r.id))));
}
const rowFields=[['metric','Outcome *'],['value','Reported value *',96],['unit','Unit *',128],['label','Sample label'],['product','Material or product'],['scale','Scale or setting'],['basis','Reporting basis'],['locator','Source location'],['doi','DOI',1000],['year','Year',4],['title','Study title']];
function rowEditor(id='',source_id=''){
 const r=id?byID.get(id):{};if(!r)throw Error('Measurement no longer available.');
 const source=sourceMap.get(source_id||r.source_id);
 dialog(id?'Edit measurement '+id:'Record a measurement',`${id&&A.checks[id]?.level==='Check'?warningBlock([A.checks[id].detail,...A.checks[id].flags]):''}<form id="edit-row" class="stack" data-id="${esc(id)}" data-source="${esc(source?.id)}">
 ${source?`<div class="note">${esc(source.title)} · ${esc(source.access)}</div>`:''}
 ${id&&heldIDs.has(id)?'<p class="note">This source is on hold or excluded. Including a row here will not override source screening.</p>':''}
 <div class="equal editor">${rowFields.filter(([k])=>!source||!['doi','year','title'].includes(k)).map(([k,t,n])=>field('row-'+k,t,r[k]||'',n||2000)).join('')}
 <label>Review status${select('row-status',['Included','Pending','Excluded'],r.status||'Included')}</label></div>
 ${area('row-note','Notes and source context',r.note||'',4000,3)}
 <p class="small">Columns marked * are required. Use the same label for outcomes measured on a common sample.</p>
 <div class="actions">${btn('save-row','Save measurement','review','primary')}${id?btn('details','Cancel','','',id):''}</div></form>`);
}
const facts=items=>'<dl>'+items.filter(([k,v])=>v!==''&&v!=null).map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('')+'</dl>';
function detail(id){
 const r=byID.get(id);if(!r)throw Error('Measurement unavailable.');
 const s=sourceMap.get(r.source_id), ch=A.checks[id]||{};
 dialog('Measurement '+id,`<div class="topline">${badge(r.source)}${badge(r.status)}</div>
 <div><div class="eyebrow">${esc(r.metric)}</div><h2>${esc(r.value)} ${esc(r.unit)}</h2>
 <p>${esc(r.label)}</p></div>
 ${ch.level==='Check'&&ch.flags?.[0]?.startsWith('Same source')?`<p class="note"><strong>Unit conflict</strong> · ${esc(ch.flags[0])}</p>`:''}
 ${r.note?`<p class="note extract">${esc(r.note)}</p>`:''}
 ${facts([['Standard value',measurement(r.normalized)+' '+r.standard],['Material',r.product],['Setting',r.scale],['Basis',r.basis],['Source',r.title],['Year',r.year],['Location',r.locator]])}
 <div class="actions">${s?.url?link(s.url,'Inspect source'):''}${doi(r.doi)}</div>
 <div class="note"><strong>Reference check · ${esc(ch.level)}</strong><p>${esc(ch.detail)}</p>${(ch.flags||[]).filter(f=>!f.startsWith('Same source')).map(x=>`<p>${esc(x)}</p>`).join('')}</div>
 ${paperFacts(rowPaper.get(id))}
 ${r.source_id?`<div>${btn('source-rows','Other measurements from this source','arrow','plain link',r.source_id)}</div>`:''}
 ${r.original?`<details><summary>Original record</summary>${facts(rowFields.map(([k,t])=>[t,r.original[k]]).concat([['Context',r.original.note]]))}</details>`:''}
 ${r.metadata?`<details><summary>Additional columns</summary>${facts(Object.entries(r.metadata))}</details>`:''}
 <div class="actions">${btn('edit','Edit','','',id)}${['Included','Excluded','Pending'].filter(t=>t!==r.status).map(t=>btn('decide-row',({Included:ch.level==='Check'?'Include after review':'Include',Excluded:'Exclude',Pending:'Reopen'})[t],'',t==='Included'?'primary':'',id+'|'+t)).join('')}</div>
 ${eligible(r)?`<div class="actions line">${btn('place','Set as A','','',id+'|0')}${btn('place','Set as B','','',id+'|1')}</div>`:''}`);
}
async function filteredCSV(){
 if(!filtered.length)throw Error('No matching measurements.');
 const columns='metric value unit label product scale basis doi title year locator note id source_id source status normalized standard batch_id original_id paper_key analysis_status'.split(' ');
 const rows=filtered.map(r=>({...r,paper_key:rowPaper.get(r.id)?.key||'',analysis_status:analysisStatus(r)})), version=state;
 const alive=await request('alive');
 if(version!==state||alive.project!==P.id||alive.revision!==P.revision)throw Error('Project changed. Refresh before exporting.');
 const encode=(k,x)=>{
  let s=String(x??'');if(typeof x==='string'&&k!=='value'&&/^[\s\u0085]*'*[-=+@]/.test(x))s="'"+s;
  return '"'+s.replaceAll('"','""')+'"';
 };
 saveFile('Measurements.csv','\ufeff'+[columns.join(','),...rows.map(r=>columns.map(k=>encode(k,r[k])).join(','))].join('\r\n'),'text/csv;charset=utf-8');
}
function exportDialog(){
 dialog('Export this project',`<p>Save your sources, decisions, measurement tables, analysis, notes and reproducibility files together. Restore a separate copy by opening project.json from the extracted archive.</p>
 <div class="note">The package includes local notes and reviewer names. Inspect the files before sharing. The paper screening table lists saved decisions and reasons. Pending, excluded and withheld values remain identified in the records.</div>
 ${screenDirty()?'<p class="note">Unapplied source choices are not included. The archive uses the last saved decisions.</p>':''}
 ${unsaved()?'<p class="note">Unsaved edits to your notes will not appear in this export.</p>':''}
 <div class="actions">${btn('download','Download ZIP','export','primary')}${btn('save','Save in workspace','export')}${btn('print','Print this page')}</div><div id="saved" role="status"></div>`);
}

const studyKey=r=>JSON.stringify(r.doi?['doi',r.doi]:r.source_id?['source',r.source_id]:r.title?['title',r.title,r.year]:['batch',r.batch_id||r.source]);
const needData=(name,msg='Import a table or review candidate measurements to activate this analysis.')=>empty(name,msg,pendingButton()+btn('import','Import data','import'));
const groupTitle=g=>[g.key.toUpperCase(),g.study,g.product,g.scale,g.basis].filter(Boolean).join(' · ');
function sensitivityTable(){
 if(!A.sensitivity?.length)return '';
 const number=v=>v==null?'—':esc(Number(v.toPrecision(7)));
 const data=paged('sensitivity',A.sensitivity,gs=>table(
   ['Outcome & context','Without flags','Saved selection','Difference','Change'],
   gs.map(s=>{
    const cell=k=>`<b>${number(s[k+'_median'])}</b><br><small>${s[k+'_studies']} ${s[k+'_studies']===1?'study':'studies'} · ${s[k+'_rows']} ${s[k+'_rows']===1?'value':'values'}</small>`;
    const deltaUnit=s.unit==='%'?'pp':s.unit;
    return tr([esc(s.metric)+' · '+esc(s.unit)+'<br><small>'+esc([s.product,s.scale,s.basis].join(' · '))+'</small>',
      cell('clear'),cell('selected'),s.difference==null?'—':number(s.difference)+' '+esc(deltaUnit),
      s.relative_percent==null?'—':number(s.relative_percent)+'%']);
   })),8);
 return section('Sensitivity to source selection',
   `<p>Compare the saved analysis with the same records after removing every flagged source. Each study contributes one median per matching context.</p>
   ${data}<p class="small">The table shows the median of study medians. Only records with an identified study, material, setting and reporting basis are compared. The change uses a positive unflagged median as its reference. Differences describe the available evidence and cannot establish a treatment effect.</p>`,
   goLink('screening','Review choices','small'));
}
function groups(){
 const header=hero('Descriptive analysis','Study summaries','Summaries keep studies, materials, settings, units and reporting bases separate. Select any group to see its contributing records.');
 if(!accepted.length)return header+needData('No included observations');
 return header+sensitivityTable()+warningBlock(A.warnings)+section('Within-study groups',`<div class="filter"><label>Outcome${select('group-metric',A.metrics,view.groupMetric,'All outcomes')}</label>${field('group-search','Search studies or materials',view.groupSearch||'')}</div><div class="stack" id="group-table"></div>`);
}
function refreshGroups(){
 const term=(view.groupSearch||'').trim().toLowerCase();
 const list=A.groups.filter(g=>(!view.groupMetric||g.metric===view.groupMetric)&&groupTitle(g).toLowerCase().includes(term));
 $('#group-table').innerHTML=paged('groups',list,gs=>table(['Outcome & context','n','Mean','Median','Min – max','Sample SD','Unit'],gs.map(g=>tr([
 btn('group',esc(g.metric),'','link',g.key)+'<br><small>'+esc(groupTitle(g))+'</small>',g.n,fmt(g.mean,6),fmt(g.median,6),fmt(g.min,6)+' – '+fmt(g.max,6),fmt(g.sd,6),esc(g.unit)]))));
}
function compare(){
 const first=hero('Compatibility review','Compare records','Choose two included measurements. Differences are descriptive and depend on the reporting basis and study context.');
 if(accepted.length<2)return first+needData('Two included observations required');
 const options=accepted.map(r=>[r.id,[r.id,r.metric,r.label,r.value,r.unit].filter(Boolean).join(' · ')]);
 return first+`<div class="actions">${btn('swap','Swap A and B','compare')}${btn('matches','Find matches for A','library')}</div>
 <div class="equal">${[0,1].map(i=>`<section class="box stack"><label>${i?'B · Reference':'A · Observation'}${select('pair'+i,options,selection[i])}</label><div class="stack" id="sample-${i}"></div></section>`).join('')}</div><div id="difference" class="box stack" aria-live="polite"></div>`;
}
let lastContrast=null;
async function updateCompare(){
 const ticket=++compareRun;
 lastContrast=null;
 const [a,b]=selection;
 for(const i of [0,1]){
  const r=byID.get(selection[i]);
  $('#sample-'+i).innerHTML=`<h2>${measurement(r.normalized)} ${esc(r.standard)}</h2>${facts([['From',r.value+' '+r.unit],['Label',r.label],['Material',r.product],['Scale',r.scale],['Basis',r.basis],['Source',r.doi||r.title||r.source]])}<div>${btn('details','Inspect '+esc(r.id),'arrow','link',r.id)}</div>`;
 }
 const el=$('#difference');
 if(a===b){el.textContent='Select two different records.';return}
 el.textContent='Checking the selected records…';
 try{
  const r=await call('compare',{a,b});if(!el.isConnected||ticket!==compareRun)return;
  lastContrast={a,b,result:r,digest:A.digest};
  el.innerHTML=(r.compatible?`<h2>Difference · A minus B</h2><h3>${measurement(r.delta)} ${esc(r.unit)} · ${r.percent==null?'Relative change undefined':fmt(r.percent,5)+'% relative to B'}</h3>`:
  `<h2>Comparison withheld</h2><p>Check ${esc(r.conflicts.join(', '))}.</p>`)+warningBlock(r.warnings)+`<div>${btn('contrast','Export comparison','export')}</div>`;
 }catch(err){if(el.isConnected&&ticket===compareRun)el.textContent=err.message}
}
function matches(){
 const a=byID.get(selection[0]);
 const list=accepted.filter(r=>r.id!==a.id&&['metric','standard','product','scale','basis'].every(k=>r[k]===a[k])&&studyKey(r)===studyKey(a));
 dialog('Possible references',`<p>${list.length} candidates share the recorded context. The comparison checks source identity again.</p>`+
 paged('match',list,rs=>rs.map(r=>btn('reference',esc([r.id,r.label,r.value+' '+r.unit].filter(Boolean).join(' · ')),'arrow','',r.id)).join('')));
}
function graph(g){
 const xs=g.points.map(p=>p.x),ys=g.points.map(p=>p.y);
 function scale(nums,start,len){
  let low=Math.min(...nums),high=Math.max(...nums);
  const pos=x=>start+(high===low ? 0.5 :(x-low)/(high-low))*len;
  return {low,high,pos};
 }
 const X=scale(xs,117,502),Y=scale(ys,298,-260);
 const needsOffset=s=>s.low!==s.high&&(s.high-s.low)<Math.max(Math.abs(s.low),Math.abs(s.high),1e-3)*1e-4;
 const axis=(s,i)=>{const value=(needsOffset(s)?0:s.low)+(s.high-s.low)*i/4;return value===0?'0':Number(value.toPrecision(5)).toString()};
 const title=(s,metric,unit)=>metric+' ('+unit+')'+(needsOffset(s)?' · offset from '+String(s.low):'');
 const shorten=s=>s.length>65?s.slice(0,62)+'…':s;
 const tick=(s,i)=>s.low===s.high?s.pos(s.low):(s===X?117+502*i/4:298-260*i/4);
 const ticks=s=>s.high===s.low?[0]:[0,1,2,3,4];
 const line=g.slope!=null?`<line x1="${X.pos(X.low)}" x2="${X.pos(X.high)}" y1="${Y.pos(g.intercept+g.slope*X.low)}" y2="${Y.pos(g.intercept+g.slope*X.high)}" stroke="#744522" stroke-width="1.8" clip-path="url(#plot-mask)"/>`:'';
 return `<svg id="scatter" class="plot" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 680 375" role="img" aria-label="Paired measurements" style="font-family:'Times New Roman',serif;font-size:15px"><title>${esc(g.x_metric+' ('+g.x_unit+') vs '+g.y_metric+' ('+g.y_unit+')')}</title><defs><clipPath id="plot-mask"><rect x="117" y="38" width="502" height="260"/></clipPath></defs>
 <text x="35" y="19" font-weight="bold">${esc(shorten('Y · '+title(Y,g.y_metric,g.y_unit)))}</text>
 <text x="365" y="358" text-anchor="middle" font-weight="bold">${esc(shorten('X · '+title(X,g.x_metric,g.x_unit)))}</text>
 <path d="M117 38 V298 H619" fill="none" stroke="black"/>
 ${ticks(Y).map(i=>`<line x1="117" y1="${tick(Y,i)}" x2="619" y2="${tick(Y,i)}" stroke="#a88c71" stroke-dasharray="3 6"/><text x="106" y="${tick(Y,i)+5}" text-anchor="end">${axis(Y,i)}</text>`).join('')}
 ${ticks(X).map(i=>`<text x="${tick(X,i)}" y="326" text-anchor="middle">${axis(X,i)}</text>`).join('')}
 ${line}${g.points.map((p,i)=>`<circle cx="${X.pos(p.x)}" cy="${Y.pos(p.y)}" r="4.4" stroke="#3d210d" fill="#c49a70" data-act="point" data-val="${i}" style="cursor:pointer"><title>${esc(p.label)} · ${p.x}, ${p.y}</title></circle>`).join('')}</svg>`;
}
function pairs(){
 const head=hero('Matched outcomes','Paired outcomes','Inspect matched samples and compare the errors of a straight line and a mean baseline when each sample is held out in turn.');
 if(!A.pairs.length)return head+needData('No complete series yet','Pair two outcomes using the same sample label, study, material, setting and basis. At least three unique matched labels are required. Assign sample labels from the original study. A shared text location alone cannot establish a match. Repeated or ambiguous matches are omitted.')+warningBlock(A.warnings);
 const g=A.pairs.find(s=>s.key===pairKey)||A.pairs[0];pairKey=g.key;
 const tags=A.pairs.map(s=>[s.key,[s.x_metric+' × '+s.y_metric,groupTitle(s)].join(' · ')]);
 const detail=`<label>Paired series${select('series',tags,g.key)}</label>`+
 metrics([['Pairs',g.n,'Matched labels'],['Association',fmt(g.r,4),'Pearson r'],['Line error',fmt(g.loo_mae,5),esc(g.y_unit)+' · MAE'],['Mean error',fmt(g.baseline_mae,5),esc(g.y_unit)+' · MAE']]);
 const axes=`<div class="topline"><span>Y · ${esc(g.y_metric)} (${esc(g.y_unit)})</span>${btn('svg','Download SVG','export')}</div>${graph(g)}<p class="center">X · ${esc(g.x_metric)} (${esc(g.x_unit)})</p>
 <p class="small">MAE is mean absolute error on held-out labels. A dash means a statistic could not be estimated. Results apply to this series and do not establish performance at another scale.</p>`;
 return head+detail+section(groupTitle(g),axes)+section('Linked observations',paged('points',g.points,points=>table(['Label',esc(g.x_metric),esc(g.y_metric)],points.map(p=>tr([esc(p.label),btn('details',measurement(p.x)+' '+esc(g.x_unit),'','link',p.x_id),btn('details',measurement(p.y)+' '+esc(g.y_unit),'','link',p.y_id)])))))+warningBlock(A.warnings);
}
function scales(){
 const head=hero('From lab to industry','Scale & impact','Identify which performance, cost and environmental outcomes have actually been measured at each scale.');
 if(!accepted.length)return head+needData('No measurements to map');
 const bins=new Map();
 for(const r of accepted){
  const key=JSON.stringify([r.metric,r.scale]);
  if(!bins.has(key))bins.set(key,{metric:r.metric,scale:r.scale,ids:[],sources:new Set()});
  const b=bins.get(key);b.ids.push(r.id);
  if(r.doi||r.source_id||r.title)b.sources.add(studyKey(r));
 }
 view.bins=[...bins.values()].map((b,i)=>({...b,i})).sort((a,b)=>a.metric.localeCompare(b.metric)||a.scale.localeCompare(b.scale));
 const renderBins=list=>paged('scales',list,ss=>table(['Outcome','Reported scale','Named sources','Rows'],ss.map(b=>tr([esc(b.metric),esc(b.scale||'Unspecified'),b.sources.size,btn('bin',b.ids.length+' records','arrow','link',b.i)]))));
 const impact=accepted.filter(r=>/gwp|emission|energy|cost|footprint|economic|carbon intensity|warming|price|成本|碳排|能耗/i.test(r.metric));
 const groups=uniq(impact.map(r=>r.basis).filter(Boolean));
 return head+section('Evidence by setting',renderBins(view.bins)+`<p class="small">Counts describe the project. They do not measure scale effects. A source can contribute to several settings.</p>`)+section('Economic and environmental reporting',
 impact.length?`<p>${impact.length} included rows have impact-related outcome names. ${groups.length} distinct reporting bases are specified. ${count(impact,r=>!r.basis)} rows need a basis check.</p><p class="note">Check the functional unit, currency, system boundary, reference and year. Use matched comparisons within one study.</p><div>${btn('impact-rows','Inspect impact rows','arrow','primary')}</div>`:
 '<p>No included outcome name currently indicates cost, energy, emissions or environmental footprint. Review outcome labels before drawing conclusions.</p>');
}

function notes(){
 return hero('Interpretation','Project notes','Record your question, interpretation, limitations and next steps. Saved notes travel with the project archive.')+
 section('Research record',field('project-name','Project name',view.name??P.name)+area('project-q','Research question',view.q??P.question,1000,3)+area('project-notes','Notes',draft,20000,10,'Describe the evidence, uncertainties and missing comparisons.')+
 `<div class="topline">${btn('notes','Save notes','review','primary')}<span class="small" id="draft-state">${unsaved()?'Unsaved changes':'Saved in this project'}</span></div><p class="small">Changing this record starts a new review version. Finish the record before submitting it to reviewers.</p>`);
}
function unsaved(){return !!P&&(draft!==noteSaved||view.name!=null&&view.name!==P.name||view.q!=null&&view.q!==P.question)}
function registry(){
 const head=hero('Quantitative integrity','Number audit','Build a statement from this project’s calculated quantities. The audit verifies registered numbers and leaves scientific interpretation to the reviewer.');
 if(!Object.keys(A.registry).length)return head+needData('No registered values yet');
 return head+section('Check a statement',area('claim','Observation',claim,15000,5,'Write your text and insert a registered value below.')+
 `<div class="actions">${btn('audit','Check statement','review','primary')}${btn('clear-audit','Clear')}</div><div id="audit-result">${checked}</div>`)+
 section('Registered quantities',field('key-search','Search names and keys',view.keySearch||'')+'<div class="stack" id="keys"></div>');
}
function refreshKeys(){
 const list=Object.entries(A.registry).filter(([k,r])=>(k+' '+r.desc).toLowerCase().includes((view.keySearch||'').trim().toLowerCase()));
 $('#keys').innerHTML=paged('keys',list,items=>table(['Description','Value','Insert','Source rows'],items.map(([k,r])=>tr([esc(r.desc),esc(r.display),btn('insert',esc(k),'plus','plain link',k),r.ids?.length?btn('key-rows',String(r.ids.length),'arrow','plain link',k):'—']))));
}
const criteria={
 Traceability:'Verify each observation against its source and resolve every pending measurement.',
 Comparability:'Inspect units, repeated samples, scales and functional boundaries. Check the basis for all contrasts.',
 Interpretation:'Check the saved notes and numeric claims against the included evidence, exclusions and limitations.'
};
function review(){
 const history=P.reviews||[],digest=state.review_digest;
 const archive=P.review_history||[];
 const active=history.filter(h=>h.digest===digest);
 let stages='',opened=false;
 for(const [stage,rule] of Object.entries(criteria)){
  const last=active.findLast(h=>h.stage===stage),done=last?.decision==='Approve',proposed=last?.decision==='Propose';
  const status=done?'Approved':opened?'Waiting':proposed?'Awaiting second review':last?'Returned':'Ready';
  const can=!opened&&!done;
  stages+=`<div class="source stack"><div class="topline"><h3>${stage}</h3>${badge(status)}</div><p>${rule}</p>${last?`<p>${esc(last.reviewer)} · ${esc(last.note)}</p>`:''}
  ${can?`<div class="equal">${field('reviewer','Your name',reviewDraft.reviewer||'',100)}${area('rationale','Review rationale',reviewDraft.note||'',2000,2)}</div>
  <div class="actions">${(proposed?['Approve','Return']:['Propose']).map(d=>btn('decision',d,'review',d==='Return'?'':'primary',stage+'|'+d)).join('')}</div>`:''}</div>`;
  if(!done)opened=true;
 }
 return hero('Independent review','Review & history','A different reviewer must assess each proposal. Names are self-declared. Evidence and note edits change the version under review.')+
 section('Review this version',stages+`<p class="key small">Version · ${esc(digest)}</p>`)+
 (history.length?section('Decisions',paged('decisions',history.slice().reverse(),items=>items.map(h=>`<div class="source"><h3>${esc(h.stage+' · '+h.decision)}</h3><span>${esc(h.reviewer)} · ${h.digest===digest?'Current version':'Earlier version'}</span><p>${esc(h.note)}</p></div>`).join(''))):'')+
 (archive.length?section('Earlier decisions from restored files',`<p>These decisions are historical. They carry no approval for the active project.</p>`+paged('archived',archive.slice().reverse(),items=>items.map(h=>`<div class="source"><h3>${esc(h.stage+' · '+h.decision)}</h3><span>${esc(h.reviewer)} · ${esc(dateStr(h.time))}</span><p>${esc(h.note)}</p></div>`).join(''))):'')+
 (P.history?.length?section('Restored activity',paged('earlier',P.history.slice().reverse(),events=>table(['Time','Action','Details'],events.map(e=>tr([esc(dateStr(e.time)),esc(e.action),esc(e.detail)]))))):'')+
 section('Activity',paged('history',P.events.slice().reverse(),events=>table(['Time','Action','Details'],events.map(e=>tr([esc(dateStr(e.time)),esc(e.action),esc(e.detail)])))));
}
const briefs=[
  [
    "Research steward",
    "Check how closely the selected publications answer the question. Identify missing outcomes, selection bias, search limits and candidates that still require source verification."
  ],
  [
    "Evidence analyst",
    "For each reported value, verify its locator, context, unit, scale, material and reporting basis. Keep conventional controls and experimental measurements distinct."
  ],
  [
    "Scale reviewer",
    "Identify which claims concern laboratory observations, practical demonstrations or commercial use. Flag unmeasured transitions and possible dependence among outcomes from a shared study."
  ],
  [
    "Impact analyst",
    "Compare only records with compatible functional units, boundaries, comparators, currency year and scope. Separate measured environmental outcomes from model estimates."
  ],
  [
    "Figure editor",
    "Review denominators, panel labels, units, missing observations and source coverage. Check that the figure represents the selected records faithfully."
  ],
  [
    "Reproducibility auditor",
    "Check the exported manifest, included and excluded identifiers, transformations, registered numbers, comparison logic and reviewer history. Identify any discrepancy before interpreting results."
  ]
]
;
function brief(){
 const [role,task]=briefs[roleIndex];
 return [role,task,'Use only the supplied project. Cite identifiers and original locations. Mark unresolved discrepancies and do not fill gaps by guessing. This is a review brief, not a decision.',
 'Question · '+P.question,'Analysis ID · '+A.digest,'Source screening · '+flaggedPapers.length+' flags · '+A.withheld+' reviewed values withheld. Check the saved decisions in tables/paper-screening.csv.', ...Object.entries(A.registry).slice(0,90).map(([k,v])=>k+' · '+v.desc+' · '+v.display),
 'Check all details in the project archive. This summary lists up to 90 registered quantities.'].join('\n\n');
}
function methods(){
 return hero('Research design','Methods & roles','MICP Atlas supports Microbially Induced Carbonate Precipitation studies and other quantitative evidence projects.',true)+
 section('How evidence enters the project',`<p>Search sends the terms derived from your question to public literature indexes. The service checks available open text and public abstracts. A publication with metadata alone contributes no automatic measurements. Coverage is selective. Check the search terms and source links.</p>
 <p>Search results are saved separately for each project. Automatic candidates require manual verification of the value, outcome, unit, comparator and reporting basis. Only included observations from eligible sources enter summaries.</p>
 <p>To work offline, import UTF-8 CSV or TSV with metric, value and unit. Label links outcomes from the same sample. Use title or DOI to mark a study, then add material, scale, basis and locator.</p>
 <p>${link('https://europepmc.org/RestfulWebService','Europe PMC')} · ${link('https://www.crossref.org/','Crossref')}</p>`)+
 section('Flagged evidence',`<p>Use Report concern on a publication or a measurement to record an issue locally. The screening table also collects evidence limits, conflicting records, publication notices and unit problems. Each reason needs review against the original source.</p>
 <p>In Flagged evidence, check the sources to keep, then apply and confirm your choices. Select none to exclude all flagged sources. The table distinguishes the saved decision from an unsaved selection. All analyses and exports use the saved decisions.</p>${A?.screening?goLink('screening'):''}`)+
 section('Additional checks for MICP',`<p>The workbench can compare a measurement with a limited local index of previously extracted MICP results. It checks the DOI, outcome, converted unit and value. The index cannot supply a missing observation or add a study to your project.</p>
 <p>Aligned means the four fields agree within rounding precision. Partial means only the source is recognized. Check flags a unit or value that needs closer inspection. Unmatched often means a new source. These checks cannot establish an observation’s validity.</p>
 <p>General topics use the same import, review, comparison, paired analysis and audit tools. Always check the material, setting and functional unit before generalizing from lab to industry.</p>`)+
 section('Review briefs',`<p>Prepare a local brief for an independent reviewer. Nothing is sent to a model. Review content before sharing it.</p>${P?`<label>Reviewer role${select('role',briefs.map(([t],i)=>[i,t]),roleIndex)}</label>
 <label>Brief<textarea id="brief" rows="9" readonly>${esc(brief())}</textarea></label><div>${btn('brief','Download brief','export')}</div>`:'<p>Open a project to prepare a brief with its calculated quantities.</p>'}`);
}

// A paper decision controls eligibility. A row keeps its own review status.
let papers=[],flaggedPapers=[],paperMap=new Map(),rowPaper=new Map(),sourcePaper=new Map(),heldIDs=new Set();
let chosen=new Set(),matchingPapers=[];
function installScreen(next,changed){
 const before=paperMap,prior=chosen;
 papers=next?.screening||[];
 paperMap=new Map();sourcePaper=new Map();rowPaper=new Map();heldIDs=new Set(next?.held_ids||[]);
 flaggedPapers=papers.filter(t=>t.reasons.length);chosen=new Set();
 for(const t of papers){
  paperMap.set(t.key,t);
  if(t.source_id)sourcePaper.set(t.source_id,t);
  for(const id of t.ids)rowPaper.set(id,t);
  if(t.reasons.length){
   const old=before.get(t.key);
   const reuse=!changed&&old&&old.signature===t.signature&&old.decision===t.decision;
   if(reuse?prior.has(t.key):t.decision==='Include')chosen.add(t.key);
  }
 }
 if(changed){matchingPapers=[]}
}
const eligible=r=>r?.status==='Included'&&!heldIDs.has(r.id);
const analysisStatus=r=>r.status==='Included'&&heldIDs.has(r.id)?'Withheld':r.status;
const paperName=t=>t.title||t.doi||t.source_id||('Measurement '+(t.ids[0]||''));
const screenDirty=()=>flaggedPapers.some(t=>chosen.has(t.key)!==(t.decision==='Include'));
const savedLabel=t=>({Clear:'No flags',Hold:'On hold',Include:'Included',Exclude:'Excluded'})[t.decision];
function totals(t){
 const obj={Included:0,Pending:0,Excluded:0};
 for(const id of t.ids){const r=byID.get(id);if(r)obj[r.status]++}
 return obj;
}
function reasonList(t){
 return (t.changed?'<p class="changed"><b>Evidence changed.</b> Review this decision again.</p>':'')+
  (t.reasons.length?'<ul class="reason-list">'+t.reasons.map(r=>'<li>'+esc(r)+'</li>').join('')+'</ul>':'<span class="small">No concern recorded.</span>');
}
function paperTitle(t){
 const s=sourceMap.get(t.source_id),r=byID.get(t.ids[0]);
 const meta=[t.source_id,s?.year||r?.year,s?.access].filter(Boolean).join(' · ');
 return `<div class="paper-id">${meta?'<small>'+esc(meta)+'</small>':''}<b>${esc(paperName(t))}</b>${t.doi?'<small>'+(t.doi===t.title?link('https://doi.org/'+encodeURI(t.doi),'Open DOI'):doi(t.doi))+'</small>':s?.url?link(s.url,'Open publication'):''}</div>`;
}
function reportButton(t){
 return t?btn('paper-note',t.note?'Edit concern':'Report concern','','plain link small',t.key):'';
}
function paperFacts(t){
 if(!t)return '';
 return `<div class="stack compact-stack line">${t.reasons.length?`<div class="topline"><b>Source screening</b>${badge(savedLabel(t))}</div>${reasonList(t)}${['Hold','Exclude'].includes(t.decision)?'<p class="small">The current analysis omits all values from this source, even rows marked Included.</p>':''}`:''}
 <div class="actions">${reportButton(t)}${t.reasons.length?btn('screen-jump','Review flagged evidence','arrow','small',t.key):''}</div></div>`;
}
function screenSummary(){
 if(!flaggedPapers.length)return '';
 const n=flaggedPapers.length, onHold=count(flaggedPapers,t=>t.decision==='Hold'),taken=count(flaggedPapers,t=>t.decision==='Include');
 const analysis=['groups','pairs','compare','scales','registry'].includes(page);
 const summary=`<b>Flagged evidence · ${n}</b><span class="small">${onHold} on hold · ${taken} included · ${n-onHold-taken} excluded · ${A.withheld} reviewed values withheld</span>`;
 return `<section class="review-strip"><div class="topline"><div class="screen-counter">${summary}</div>${goLink('screening',screenDirty()?'Review unsaved choices':'Review sources','small')}</div>
 ${analysis?`<details class="screen-reasons"><summary>Source decisions and reasons</summary><div id="decision-preview">${decisionPreview()}</div></details>`:''}</section>`;
}
function decisionPreview(){
 return paged('previewPapers',flaggedPapers,gs=>table(['Source','Reasons for review','Decision','Used'],gs.map(t=>tr([paperTitle(t),reasonList(t),badge(savedLabel(t)),t.decision==='Include'?totals(t).Included:0]))),8);
}
function screening(){
 const overview=hero('Evidence review','Flagged evidence','Check publication notices, measurement discrepancies and concerns you record. A flag calls for review. It does not establish misconduct.');
 if(!papers.length)return overview+empty('No evidence to screen','Search for literature or add your own measurements. You can report a concern from any source or record.',goLink('literature')+btn('import','Import data','import'));
 const n=flaggedPapers.length,nh=count(flaggedPapers,t=>t.decision==='Hold'),used=count(flaggedPapers,t=>t.decision==='Include');
 const counts=metrics([['Flagged',n,'Sources to check'],['On hold',nh,'Awaiting a decision'],['Included',used,'Flagged sources'],['Withheld',A.withheld,'Reviewed values']]);
 const scope=view.paperScope|| (n?'flagged':'all');
 view.paperScope=scope;
 const filters=`<div class="paper-filters no-print"><label>Show sources${select('screen-scope',[['flagged','Flagged sources'],['Hold','On hold'],['Include','Included flags'],['Exclude','Excluded flags'],['all','All sources']],scope)}</label>
 <label>Search evidence<input id="screen-find" value="${esc(view.paperFind||'')}" placeholder="Title, DOI, ID or reason"></label>
 ${btn('screen-reset','Reset filters','refresh','small')}</div>`;
 const choice=n?`<div class="screen-actions no-print"><div class="topline"><div class="actions">${btn('pick-shown','Select matches','','small')}${btn('pick-none','Select none','','small')}${btn('pick-reset','Undo changes','','small plain link')}</div>
 ${btn('screen-apply','Apply selection','review','primary')}</div><div id="selection-summary" class="small" role="status"></div></div>`:'';
 return overview+counts+section('Source decisions',`<p>${n?'Check the flagged sources to keep. Applying your selection excludes every unchecked flag, including those outside the current filter. Unflagged sources stay eligible.':'No sources are currently flagged. Use Report concern to add a reason for review.'}</p>${filters}${choice}
 <div id="screen-table" class="stack"></div>
 <p class="small line">Only values marked Included from eligible sources contribute to analysis. You can also accept pending values when confirming your selection. Individually excluded measurements stay excluded.</p>`)+
 `<details class="box"><summary>How screening works</summary><p>Each source is checked against information in this project. A DOI or publication ID can connect several measurements. Records without usable citation details are reviewed separately. Absence of a flag does not verify a source.</p>
 <p>Notices depend on available index fields and titles. Check the publisher for updates. Reports stay in this project and its export. Adding or changing evidence can reopen a decision.</p></details>`;
}
function screenTable(){
 const term=(view.paperFind||'').normalize('NFC').trim().toLowerCase().split(/\s+/).filter(Boolean);
 const scope=view.paperScope;
 matchingPapers=(scope==='all'?papers:flaggedPapers).filter(t=>{
  if(!['flagged','all'].includes(scope)&&t.decision!==scope)return false;
  if(!term.length)return true;
  const text=[t.source_id,t.title,t.doi,...t.ids,...t.reasons].join(' ').normalize('NFC').toLowerCase();
  return term.every(s=>text.includes(s));
 });
 $('#screen-table').innerHTML=paged('papers',matchingPapers,gs=>`<div class="paper-table">${table(['Keep','Source','Reasons for review','Records','Saved decision'],gs.map(t=>{
  const n=totals(t),k=t.key;
  const box=t.reasons.length?`<input type="checkbox" class="keep-paper" data-key="${k}" aria-label="Keep ${esc(paperName(t))}" ${chosen.has(k)?'checked':''}>`:'—';
  const info=t.ids.length?`${btn('paper-rows',t.ids.length+' records','','link small',k)}<small>${n.Included} accepted<br>${n.Pending} pending<br>${n.Excluded} excluded</small>`:'<small>Citation only</small>';
  return tr([box,paperTitle(t),reasonList(t)+reportButton(t),info,badge(savedLabel(t))+'<small>'+ (t.decision==='Include'||t.decision==='Clear'?n.Included:0)+' used</small>']);
 }))}</div>`,10);
 selectionSummary();
}
function selectionImpact(keys){
 let reviewed=0,pending=0,base=A.included;
 for(const t of flaggedPapers){
  const n=totals(t);
  if(t.decision==='Include')base-=n.Included;
  if(keys.has(t.key)){reviewed+=n.Included;pending+=n.Pending}
 }
 return {base,reviewed,pending};
}
function selectionSummary(){
 if(!$('#selection-summary'))return;
 const impact=selectionImpact(chosen);
 const visible=count(matchingPapers,t=>chosen.has(t.key));
 $('#selection-summary').textContent=(screenDirty()?'Unsaved · ':'')+chosen.size+' of '+flaggedPapers.length+' flags selected'+(chosen.size>visible?' ('+(chosen.size-visible)+' outside filter)':'')+' · '+impact.reviewed+' reviewed values and '+impact.pending+' pending in selection · '+A.included+' values in current analysis';
}
function applyDialog(){
 const {base,reviewed,pending}=selectionImpact(chosen);
 const names=flaggedPapers.filter(t=>chosen.has(t.key));
 const n=names.length;
 dialog(n?'Apply source decisions?':'Exclude all flagged sources?',`<p>Keep <b>${n}</b> flagged sources and exclude <b>${flaggedPapers.length-n}</b>. These choices cover all pages and filters. Only the saved decisions affect your analysis.</p>
 ${n?`<details ${n<=5?'open':''}><summary>Selected sources · ${n}</summary><ol class="reason-list">${names.map(t=>'<li>'+esc(paperName(t))+'</li>').join('')}</ol></details>`:''}
 ${pending?`<label class="inline-check"><input type="checkbox" id="accept-pending"><span>Also include <b>${pending}</b> pending values from the selected sources. I have checked these values against their sources.</span></label>`:''}
 <p class="note" id="screen-impact" data-base="${base+reviewed}" data-pending="${pending}" aria-live="polite"></p>
 <p class="small">Individually excluded rows remain excluded. A change to saved evidence requires fresh review.</p>
 <div class="actions">${btn('screen-save',n?'Confirm selection':'Exclude all flagged sources','review','primary')}${btn('close','Cancel')}</div>`);
 updateImpact();
}
function updateImpact(){
 const el=$('#screen-impact');if(!el)return;
 const total=Number(el.dataset.base)+($('#accept-pending')?.checked?Number(el.dataset.pending):0);
 el.textContent='Measurements in analysis · '+A.included+' → '+total+(Number(el.dataset.pending)&&!$('#accept-pending')?.checked?'. Pending values will stay out of the analysis.':'');
}
function noteDialog(k){
 const t=paperMap.get(k);if(!t)throw Error('Refresh the source list first.');
 dialog(t.note?'Edit concern':'Report a concern',`${paperTitle(t)}${t.reasons.length?reasonList(t):''}
 ${area('concern-note','Why should this source be checked?',t.note,1000,4,'Describe what you noticed and where it appears.')}
 <p class="small">This report stays in your project and export. A new or revised concern places this source on hold for review. Removing the only concern returns its reviewed values to the analysis.</p>
 <div class="actions">${btn('concern-save','Save concern','review','primary',k)}${t.note?btn('concern-clear','Remove my concern','','',k):''}${btn('close','Cancel')}</div>`);
}
function openScreen(key=''){
 closeDialog();view.paperFind='';view.paperScope=flaggedPapers.length?'flagged':'all';view.offsets??={};
 const pos=flaggedPapers.findIndex(t=>t.key===key);
 view.offsets.papers=pos<0?0:Math.floor(pos/10);
 go('screening');
 if(pos>=0)$('#screen-table input[data-key="'+key+'"]')?.focus();
}


const transitionSet=new Set(['concern-save','concern-clear','screen-save','new','switch','create','search','cancel','commit','save-row','decide-row','decision','notes','save','download','stop','refresh','restore-file','csv','audit','contrast']);
function requireSaved(){
 if(unsaved())throw Error('Save Project notes before changing projects.');
}
async function change(op,data,destination,message){
 const preserveFilter=op==='row'&&data.row.id&&page==='library'?view.library:null;
 const offset=view.offsets?.records||0;
 const updated=await call(op,data);
 adopt(updated);closeDialog();
 if(op==='notes'){draft=P.notes;noteSaved=draft;delete view.name;delete view.q}
 if(op==='decision')reviewDraft={};
 if(op==='search'){question='';view.access='';view.sourceSearch='';view.offsets={}}
 if(op==='row'||op==='import'){
  view.library=clearFilters();view.offsets={};view.groupMetric='';view.groupSearch='';
  if(preserveFilter){view.library=preserveFilter;view.offsets.records=offset}
 }
 go(destination||page,op!=='row'&&op!=='decision'&&op!=='notes');
 if(message)toast(message);
}
function step(v){
 const [tag,delta]=v.split(',');view.offsets[tag]+=Number(delta);
 if(tag==='papers'){screenTable();$('#screen-table').scrollIntoView({block:'start'});return}
 if(tag==='previewPapers'){$('#decision-preview').innerHTML=decisionPreview();$('#decision-preview').scrollIntoView({block:'start'});return}
 const targets={records:['#tableArea',refreshLibrary],groups:['#group-table',refreshGroups],sources:['#sources',refreshSources],keys:['#keys',refreshKeys]};
 if(targets[tag]){targets[tag][1]();$(targets[tag][0]).scrollIntoView({block:'start'});return}
 if(tag==='match'){matches();return}
 render();const item=$('[data-act=step][data-val="'+tag+',1"]');item?.closest('section')?.scrollIntoView({block:'start'});
}
async function act(a,v,el){
 switch(a){
 case 'menu':toggleMenu();break;
 case 'screen-jump':openScreen(v);break;
 case 'paper-note':noteDialog(v);break;
 case 'paper-rows':{
  const t=paperMap.get(v);openRows({ids:new Set(t.ids),subtitle:paperName(t)});break;
 }
 case 'screen-reset':
  view.paperFind='';view.paperScope=flaggedPapers.length?'flagged':'all';view.offsets.papers=0;render();break;
 case 'pick-shown':for(const t of matchingPapers)if(t.reasons.length)chosen.add(t.key);screenTable();break;
 case 'pick-none':chosen.clear();screenTable();break;
 case 'pick-reset':chosen=new Set(flaggedPapers.filter(t=>t.decision==='Include').map(t=>t.key));screenTable();break;
 case 'screen-apply':applyDialog();break;
 case 'screen-save':{
  const next=await call('paper-decisions',{include:[...chosen],promote:!!$('#accept-pending')?.checked});
  adopt(next);chosen=new Set(flaggedPapers.filter(t=>t.decision==='Include').map(t=>t.key));closeDialog();
  view.paperScope='flagged';view.paperFind='';view.offsets={};go('screening');
  toast('Source decisions saved. '+A.included+' measurements in analysis.');break;
 }
 case 'concern-clear':case 'concern-save':{
  const remove=a==='concern-clear',note=remove?'':$('#concern-note').value.trim();
  if(!remove&&!note)throw Error('Enter your reason for review.');
  if(remove&&!confirm('Remove your report? If no other concern remains, the source becomes eligible again.'))return;
  const next=await call('paper-note',{key:v,note});adopt(next);openScreen(v);
  toast(remove?'Report removed. Source screening updated.':'Concern saved in this project.');break;
 }
 case 'close':closeDialog();break;
 case 'refresh':{
  let st=await request('state');
  const dropChoices=screenDirty()&&(P?.id!==st.project?.id||A?.digest!==st.analysis?.digest);
  if(dropChoices&&!confirm('The saved evidence changed in another window. Discard unapplied source choices and refresh? Choose Cancel to keep your local selection.'))return;
  let keep=unsaved();
  if(keep){
   const changed=P?.id!==st.project?.id;
   const mismatch=changed||['name','question','notes'].some(k=>P[k]!==st.project[k]);
   if(mismatch){
    const problem=changed?'Another window switched projects.':'Another window changed the saved project notes.';
    if(!confirm(problem+' Discard your local draft and refresh? Choose Cancel to keep it and copy your edits first.'))return;
    keep=false;
   }
  }
  adopt(st);if(dropChoices)chosen=new Set(flaggedPapers.filter(t=>t.decision==='Include').map(t=>t.key));
  if(!keep){draft=P?.notes??null;noteSaved=draft||'';delete view.name;delete view.q}
  closeDialog();render();toast('Workspace refreshed.');break;
 }
 case 'new':case 'switch':
  requireSaved();await change('switch',{id:a==='new'?'':v},'home');break;
 case 'blank':
  dialog('Create an empty project',field('blank-name','Project name')+area('blank-question','Research question (optional)',question,1000,3)+btn('create','Create project','plus','primary'));break;
 case 'create':requireSaved();await change('create',{name:$('#blank-name').value,question:$('#blank-question').value},'home');break;
 case 'more':
  question=question||P.question||'';dialog('Add literature to this project',ask(true));break;
 case 'search':{
  const q=$('#question').value.trim();
  if(!q)throw Error('Enter one research question first.');
  if(unsaved())throw Error('Save Project notes before starting a new search.');
  await change('search',{question:q,append:!!P},'literature');break;
 }
 case 'cancel':await change('cancel',{},'literature','Search cancelled.');break;
 case 'restore':dialog('Restore project',`<p>Choose project.json from an extracted project archive. This creates a separate local copy. Prior approvals will not transfer.</p><input type="file" id="restore-file" hidden accept=".json,application/json">${btn('choose-json','Choose project.json','import')}`);break;
 case 'choose-json':$('#restore-file').value='';$('#restore-file').click();break;
 case 'import':startImport();break;
 case 'choose':(el.closest('dialog,section')?.querySelector('input[type=file]')||$('#file'))?.click();break;
 case 'paste':await preview($('#pasted').value,'Pasted data');break;
 case 'commit':{
  if(!upload)throw Error('Check your table first.');
  const create=!P||$('#destination')?.value==='new';if(create)requireSaved();
  await change('import',{new:create,csv:upload.csv,filename:upload.name.slice(0,200),name:$('#import-name').value,question:$('#import-question').value},'library','Measurements saved.');break;
 }
 case 'step':step(v);break;
 case 'source-rows':closeDialog();openRows({source_id:v});break;
 case 'add':rowEditor();break;
 case 'capture':rowEditor('',v);break;
 case 'edit':rowEditor(v);break;
 case 'details':detail(v);break;
 case 'metric':openRows({analysis:'Included',metric:v});break;
 case 'flagged':openRows({check:'Check'});break;
 case 'pending':openRows({status:'Pending'});break;
 case 'save-row':case 'decide-row':{
  view.wasPending=page==='library'&&view.library?.status==='Pending';
  let row;
  if(a==='decide-row'){const [id,status]=v.split('|');row={id,status}}
  else{
   const el=$('#edit-row');row={id:el.dataset.id,source_id:el.dataset.source};
   for(const [k] of [...rowFields,['status'],['note']])if($('#row-'+k))row[k]=$('#row-'+k).value;
  }
  await change('row',{row},page==='literature'?'library':page,'Measurement saved.');break;
 }
 case 'reset':openRows({});break;
 case 'sort':{const q=view.library;q.dir=q.sort===v?-q.dir:1;q.sort=v;view.offsets.records=0;refreshLibrary();break}
 case 'csv':await filteredCSV();break;
 case 'group':{const g=A.groups.find(s=>s.key===v);openRows({ids:new Set(g.ids),subtitle:groupTitle(g)});break}
 case 'bin':{let b=view.bins.find(x=>x.i===Number(v));openRows({ids:new Set(b.ids),subtitle:b.metric+' · '+(b.scale||'Unspecified')});break}
 case 'impact-rows':openRows({ids:new Set(accepted.filter(r=>/gwp|emission|energy|cost|footprint|economic|carbon intensity|warming|price|成本|碳排|能耗/i.test(r.metric)).map(r=>r.id)),subtitle:'Economic and environmental outcomes'});break;
 case 'point':{
  const g=A.pairs.find(p=>p.key===pairKey),p=g.points[Number(v)];
  dialog('Matched sample',`<h3>${esc(p.label)}</h3>${btn('details',esc(g.x_metric+' · '+p.x+' '+g.x_unit),'arrow','',p.x_id)}${btn('details',esc(g.y_metric+' · '+p.y+' '+g.y_unit),'arrow','',p.y_id)}`);break;
 }
 case 'svg':{
  const svg=$('#scatter').cloneNode(true);
  for(const dot of svg.querySelectorAll('circle')){dot.removeAttribute('data-act');dot.removeAttribute('data-val');dot.removeAttribute('style')}
  saveFile('Paired-outcomes.svg',new XMLSerializer().serializeToString(svg),'image/svg+xml');break;
 }
 case 'place':{const [id,i]=v.split('|');selection[+i]=id;closeDialog();go('compare');break}
 case 'swap':selection.reverse();render();break;
 case 'matches':view.offsets??={};view.offsets.match=0;matches();break;
 case 'reference':selection[1]=v;closeDialog();render();break;
 case 'contrast':{
  if(!lastContrast)return;
  const record=lastContrast;
  const result=await call('compare',{a:record.a,b:record.b});
  saveFile('Comparison.json',JSON.stringify({...record,result,A:byID.get(record.a),B:byID.get(record.b)},null,2),'application/json');break;
 }
 case 'notes':
  await change('notes',{name:$('#project-name').value,question:$('#project-q').value,text:$('#project-notes').value},'notes','Project saved.');break;
 case 'brief':saveFile('Review-brief.txt',brief());break;
 case 'insert':{
  const box=$('#claim'),left=box.selectionStart,right=box.selectionEnd;
  const token=(left&&/\S/.test(box.value[left-1])?' ':'')+'{{stat:'+v+'}}'+(right<box.value.length&&/\S/.test(box.value[right])?' ':'');
  box.setRangeText(token,left,right,'end');claim=box.value;checked='';$('#audit-result').innerHTML='';box.focus();break;
 }
 case 'clear-audit':claim=checked='';$('#audit-result').innerHTML='';$('#claim').value='';break;
 case 'key-rows':openRows({ids:new Set(A.registry[v].ids),subtitle:A.registry[v].desc});break;
 case 'audit':{
  const text=claim,revision=A.digest;
  const out=await call('audit',{text});
  if(text===claim&&A.digest===revision){
   checked=`<div class="note extract"><strong>${out.valid?'Numbers resolved':'Review required'}</strong><p>${esc(out.valid?out.text:out.errors.join(' '))}</p></div>`;
   if($('#audit-result'))$('#audit-result').innerHTML=checked;
  }break;
 }
 case 'decision':{
  if(screenDirty())throw Error('Apply or undo your source choices before submitting a review.');
  if(unsaved())throw Error('Save your notes before submitting a review.');
  const [stage,decision]=v.split('|');
  await change('decision',{stage,decision,reviewer:$('#reviewer').value,note:$('#rationale').value},'review','Decision recorded.');break;
 }
 case 'export':exportDialog();break;
 case 'print':closeDialog();window.print();break;
 case 'download':case 'save':{
  const n=$('#saved');n.textContent='Preparing the archive…';
  try{
   if(a==='save'){const r=await call('save');n.textContent='Saved to '+r.folder+'\\'+r.name}
   else{
    const zip=await request('bundle?'+new URLSearchParams({project:P.id,revision:P.revision}));
    if(!zip.type.startsWith('application/zip'))throw Error('The archive was unavailable.');
    saveFile('MICP-Atlas-'+P.id+'-r'+P.revision+'.zip',zip,'application/zip');n.textContent='Download started.';
   }
  }catch(err){n.textContent='';throw err}break;
 }
 case 'exit':
  dialog('Exit MICP Atlas?',`<p>Saved projects stay on this computer. Closing the workbench stops unfinished searches. Draft notes, unsaved forms and audit text will close.</p>${unsaved()?'<p class="note">Project notes have unsaved changes.</p>':''}<div class="actions">${btn('close','Stay here')}${btn('stop','Exit workbench','exit','primary')}</div>`);break;
 case 'stop':
  await call('quit');exiting=true;document.body.innerHTML='<main class="box"><h1>Session closed</h1><p>You can close this tab. Open Start MICP Atlas.cmd to return.</p></main>';break;
 }
}
function lock(value){
 busy=value;$('#drawer')?.toggleAttribute('aria-busy',value);
 for(const t of $$('button[data-act],input,textarea,select')){
  if(value&&!t.disabled){t.disabled=true;t.dataset.locked='1'}
  if(!value&&t.dataset.locked){delete t.dataset.locked;t.disabled=false}
 }
}
document.addEventListener('click',async e=>{
 const el=e.target.closest('[data-act]'),jump=e.target.closest('a[href^="#"]');
 if(exiting||busy){e.preventDefault();return}
 if(jump){e.preventDefault();$('#toast').hidden=true;dismissMenu();go(jump.hash.slice(1));return}
 if(!el||el.disabled)return;
 const a=el.dataset.act;
 if(running()&&!['cancel','exit','stop','close','menu','refresh'].includes(a)){
  toast('Let the search finish or cancel it first.');return;
 }
 e.preventDefault();
 const mut=transitionSet.has(a);
 if((['new','switch','create','search','commit','stop','choose-json'].includes(a))&&screenDirty()&&!confirm('You have unapplied source choices. Continue without applying them?'))return;
 if(mut)lock(true);
 if($('#action-error'))$('#action-error').hidden=true;
 if($('#dialog-error'))$('#dialog-error').hidden=true;
 try{await act(a,el.dataset.val||'',el)}catch(err){errorNotice(err)}
 finally{if(mut)lock(false)}
});
document.addEventListener('submit',e=>e.preventDefault());
document.addEventListener('input',e=>{
 const {id,value}=e.target;
 if(id==='question')question=value;
 if(id==='screen-find'){view.paperFind=value;view.offsets.papers=0;screenTable()}
 if(id==='pasted'){upload=null;uploadSeq++;$('#preview').replaceChildren()}
 if(id==='claim'){claim=value;checked='';$('#audit-result').replaceChildren()}
 if(id==='find-row'){view.library.search=value;view.offsets.records=0;refreshLibrary()}
 if(id==='source-search'){view.sourceSearch=value;view.offsets.sources=0;refreshSources()}
 if(id==='key-search'){view.keySearch=value;view.offsets.keys=0;refreshKeys()}
 if(id==='group-search'){view.groupSearch=value;view.offsets.groups=0;refreshGroups()}
 if(id==='project-notes')draft=value;
 if(id==='project-q')view.q=value;
 if(id==='project-name')view.name=value;
 if(id.startsWith('project-'))$('#draft-state').textContent=unsaved()?'Unsaved changes':'Saved in this project';
 if(id==='rationale')reviewDraft.note=value;
 if(id==='reviewer')reviewDraft.reviewer=value;
});
document.addEventListener('change',async e=>{
 const el=e.target,{id,value}=el;
 if((id==='file'||id==='modal-file')&&el.files[0]){const f=el.files[0];el.value='';await preview(f,f.name)}
 if(id==='restore-file'&&el.files[0]){
  try{
   requireSaved();lock(true);
   if(el.files[0].size>60000000)throw Error('The selected project exceeds the restore limit.');
   const text=await decode(el.files[0]);let data;
   try{data=JSON.parse(text.replace(/^\ufeff/,''))}catch{throw Error('Choose project.json from the extracted ZIP.')}
   await change('restore',{data},'home','Restored as a separate project.');
  }catch(err){errorNotice(err)}finally{lock(false)}
 }
 if(el.classList.contains('keep-paper')){
  if(el.checked)chosen.add(el.dataset.key);else chosen.delete(el.dataset.key);
  selectionSummary();
 }
 if(id==='accept-pending')updateImpact();
 if(id==='screen-scope'){view.paperScope=value;view.offsets.papers=0;screenTable()}
 if(id==='destination')$('#import-info').hidden=value!=='new';
 if(id==='source-access'){view.access=value;view.offsets.sources=0;refreshSources()}
 if(id.startsWith('filter-')){view.library[id.slice(7)]=value;view.offsets.records=0;refreshLibrary()}
 if(id==='group-metric'){view.groupMetric=value;view.offsets.groups=0;refreshGroups()}
 if(id==='pair0'||id==='pair1'){selection[Number(id.slice(-1))]=value;void updateCompare()}
 if(id==='series'){pairKey=value;view.offsets.points=0;render()}
 if(id==='role'){roleIndex=+value;$('#brief').value=brief()}
});
document.addEventListener('dragover',e=>{if(e.dataTransfer.types.includes('Files')){e.preventDefault();e.target.closest('.drop')?.classList.add('over')}});
document.addEventListener('dragleave',e=>e.target.closest('.drop')?.classList.remove('over'));
document.addEventListener('drop',e=>{
 e.preventDefault();const drop=e.target.closest('.drop');if(!drop||busy||running())return;
 drop.classList.remove('over');const fs=e.dataTransfer.files;
 if(fs.length!==1)return errorNotice(Error('Drop one table at a time.'));
 void preview(fs[0],fs[0].name);
});
$('#drawer').addEventListener('cancel',e=>{e.preventDefault();if(!busy)closeDialog()});
window.addEventListener('hashchange',()=>{if(!state||busy||exiting)return;closeDialog();render(true)});
window.addEventListener('keydown',e=>{if(e.key==='Escape')dismissMenu(true)});
document.addEventListener('pointerdown',e=>{if(document.body.classList.contains('menu')&&!e.target.closest('#sidebar'))dismissMenu(true)});
window.addEventListener('beforeunload',e=>{if(!exiting&&(unsaved()||screenDirty())){e.preventDefault();e.returnValue=''}});
window.addEventListener('beforeprint',()=>{
 for(const input of $$('#main input:not([type=file]):not([type=checkbox]),#main textarea,#main select')){
  if(!input.value||input.classList.contains('has-print-value'))continue;
  const text=document.createElement('pre');text.className='print-value';
  text.textContent=input.tagName==='SELECT'?input.selectedOptions[0].textContent:input.value;
  input.classList.add('has-print-value');input.after(text);
 }
});
window.addEventListener('afterprint',()=>{
 $$('pre.print-value').forEach(e=>e.remove());
 $$('.has-print-value').forEach(e=>e.classList.remove('has-print-value'));
});
window.addEventListener('focus',heartbeat);
(async()=>{
 try{
  adopt(await request('state'));render(true);
  setInterval(()=>{if(running()||++jobPoll%20===0)void heartbeat()},850);
 }catch(e){$('#main').textContent='Could not open the local workbench. '+e.message}
})();

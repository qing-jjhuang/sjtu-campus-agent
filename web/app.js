const $ = s => document.querySelector(s);
const sid = localStorage.getItem('campus_session') || crypto.randomUUID().replaceAll('-', '');
localStorage.setItem('campus_session', sid);
let token = '', tasks = [], model = '';
const node = (tag, text='', cls='') => {
  const n = document.createElement(tag);
  n.textContent=text;
  n.className=cls;
  return n;
};
async function api(path, body={}) {
  const response = await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-Agent-Token':token},body:JSON.stringify({session_id:sid,...body})});
  const data=await response.json();
  if(!response.ok)throw new Error(data.error || '服务异常');
  return data;
}
function link(d, text) {
  const el = node('a', text);
  if (d.url.startsWith('https://')) {
    el.href=d.url; el.target='_blank'; el.rel='noopener noreferrer';
  }
  return el;
}
function message(role,text,refs=[],meta='',community=[]) {
  $('#intro').hidden=true;
  const block=node('article','',role), body=node('div','','body');
  if(role==='assistant') block.append(node('b','交我同行','speaker'));
  for(const part of text.split(/(\[[SE]\d+\])/g)){
    const ref=refs.find(x=>'['+x.citation+']'===part);
    if(ref) {
      const a=link(ref,part);
      a.title=ref.title;
      body.append(a);
    } else body.append(document.createTextNode(part));
  }
  block.append(body);
  if (community.length) {
    const nav=node('div','','forum-links');
    nav.append(node('small','到水源查看'));
    for (const item of community) nav.append(link(item,item.title+' ↗'));
    block.append(nav);
  }
  if(meta)block.append(node('small',meta,'meta'));
  $('#messages').append(block);
  return block;
}
function updateProfile(p) {
  for(const input of $('#profile').elements)if(input.name) input.value=p[input.name]||'';
  $('#identity').textContent=[p.college,p.cohort&&p.cohort+'级',p.weekly_hours&&p.weekly_hours+'h/周'].filter(Boolean).join(' · ')||'按需填写';
}
function renderTasks(list) {
  tasks=list;
  $('#progress').textContent=tasks.filter(t=>t.done).length+' / '+tasks.length;
  $('#tasks').replaceChildren();
  for (const t of tasks) {
    const label=node('label','','task'+(t.done?' done':''));
    const check=node('input'); check.type='checkbox'; check.checked=!!t.done;
    check.onchange=async()=>{
      try {renderTasks((await api('tasks',{id:t.id,done:check.checked})).tasks);}
      catch(e){check.checked=!check.checked;alert(e.message);}
    };
    label.append(check,node('span',t.title)); $('#tasks').append(label);
  }
  for(const b of document.querySelectorAll('.suggestion')){
    b.disabled=tasks.some(t=>t.title===b.dataset.title);
    b.textContent=(b.disabled?'已加入 · ':'＋ ')+b.dataset.title;
  }
}
async function addTask(title) {
  renderTasks((await api('tasks',{title})).tasks);
}
function suggest(list=[]) {
  document.querySelectorAll('.draft').forEach(n=>n.remove());
  if(!list.length)return;
  const area=node('section','','draft');
  area.append(node('small','建议任务 · 点击加入清单'));
  for(const title of list){
    const b=node('button','','suggestion'); b.dataset.title=title;
    b.onclick=async()=>{b.disabled=true;try{await addTask(title);}catch(e){b.disabled=false;alert(e.message);}};
    area.append(b);
  }
  $('#messages').append(area);
  renderTasks(tasks);
}
function explain(data){
  const n=data.nlp;
  if(!n)return;
  $('#intent').textContent=(n.topics.join(' · ')||'未判定')+(n.continuation?' · 追问':'');
  const box=$('#analysis-body');
  box.replaceChildren();
  function row(title,txt){
    if(txt)box.append(node('b',title),node('div',txt));
  }
  row('规范化问题',n.normalized);
  row('识别条件',n.entities.map(e=>(e.negated?'排除 ':'')+e.type+' · '+e.value).join('，'));
  row('检索词',n.keywords.join(' / '));
  row('同义扩展',n.expansions.join(' / '));
  const tokens=node('details');
  tokens.append(node('summary',n.segmenter+' 分词与词性'),node('p',n.tokens.map(t=>t.word+'/'+t.pos).join('  ')));
  box.append(tokens);
  if(n.predictions.length){
    row('SVM 候选意图',n.predictions.map(p=>p.label+' '+p.margin).join(' · '));
    box.append(node('small','数值为分类决策分数。最终意图还结合规则和对话上下文。'));
  }
  const methods={empty:'无适用候选',hybrid:'BM25 + BGE + 重排',reference:'按编号回查',fallback:'BM25 回退',fusion_fallback:'融合排序，重排不可用'};
  row('校方资料',methods[n.policy]);
  row('本机经验',methods[n.experience]);
  const ranked=[...data.sources,...data.experiences].filter(d=>d.match);
  if(!ranked.length)return;
  box.append(node('b','证据排名与匹配句'),node('small','两类证据分别排名。# 表示名次，重排分数越高越相关，不能当作正确率。'));
  for(const d of ranked){
    const m=d.match, card=node('details','','source');
    const ranks=['词面 '+(m.sparse_rank?'#'+m.sparse_rank:'—'),'语义 '+(m.dense_rank?'#'+m.dense_rank:'—')];
    card.append(node('summary',d.citation+'　'+ranks.join('　')),node('small',d.title),
      node('div',['BM25 '+m.bm25,m.cosine!=null?'余弦 '+m.cosine:'','RRF '+m.rrf,m.logit!=null?'重排 '+m.logit:''].filter(Boolean).join(' · ')),
      node('p',m.sentence));
    card.open=d===ranked[0];
    box.append(card);
  }
}
let category='', offset=0, lookup='', catalogSeq=0;
function topicRow(item){
  const row=node('div','','topic-row');
  row.append(link(item,item.title+' ↗'),node('small',[item.section,item.published_at,item.status].join(' · ')));
  return row;
}
async function catalog(){
  const seq=++catalogSeq;
  try{
    const result=await api('catalog',{section:category,query:lookup,offset});
    if(seq!==catalogSeq)return;
    const total=Object.values(result.counts).reduce((x,y)=>x+y,0);
    $('#catalog-count').textContent=total+' 个话题 · 本机';
    $('#sections').replaceChildren();
    for(const key of ['','学习','考试','求职','职业规划','招聘']){
      const b=node('button',(key||'全部')+' '+(key?result.counts[key]||0:total));
      b.setAttribute('aria-pressed',String(category===key));
      b.onclick=()=>{category=key;offset=0;lookup=$('#catalog-search input').value.trim();catalog();};
      $('#sections').append(b);
    }
    $('#catalog-info').textContent=result.total?'共 '+result.total+' 条 · 当前 '+(offset+1)+'–'+(offset+result.items.length):'未找到匹配的本地话题。';
    const tags=$('#catalog-tags');tags.replaceChildren();
    if(result.tags?.length)tags.append(node('small','常见标签 · 话题数'));
    for(const [word,count] of result.tags||[]){
      const b=node('button',word+' '+count);
      b.onclick=()=>{$('#catalog-search input').value=word;$('#catalog-search').requestSubmit();};
      tags.append(b);
    }
    $('#catalog-list').replaceChildren(...result.items.map(topicRow));
    $('#prev').disabled=!offset;
    $('#next').disabled=offset+result.items.length>=result.total;
  }catch(err){$('#catalog-info').textContent=err.message;}
}
$('#catalog-search').onsubmit=e=>{e.preventDefault();lookup=$('#catalog-search input').value.trim();offset=0;catalog();};
$('#prev').onclick=()=>{offset=Math.max(0,offset-10);catalog();};
$('#next').onclick=()=>{offset+=10;catalog();};
$('#catalog-import').onsubmit=async e=>{
  e.preventDefault();
  const field=$('#catalog-import textarea');
  try{
    const data=await api('catalog/import',{entries:JSON.parse(field.value)});
    field.value='';$('#import-status').textContent='已新增 '+data.added+' 个话题';
    offset=0;await catalog();
  }catch(err){$('#import-status').textContent='未能导入，请检查字段、日期和脱敏情况。';}
};
function evidence(data){
  explain(data);
  const more=$('#related-topics');
  more.hidden=!data.directory?.length;
  more.replaceChildren(node('h2','相关水源原帖'),node('small','仅作检索线索，打开原帖核对完整讨论。'),...(data.directory||[]).map(topicRow));
  const box=$('#evidence'); box.replaceChildren();
  const cases = data.experiences || [];
  document.querySelectorAll('.case-actions').forEach(n=>n.remove());
  if(cases.length>1){
    const menu=node('div','','case-actions');
    menu.append(node('small','继续了解一个案例'));
    for(const n of cases){
      const b=node('button',n.citation+' · '+n.title.split(' · ')[0]);
      b.type='button';
      b.onclick=()=>{
        const input=$('#question');
        if($('#send').disabled || input.value.trim()) { input.focus(); return; }
        input.value='展开 '+n.citation+'，具体怎么做？';
        $('#chat').requestSubmit();
      };
      menu.append(b);
    }
    $('#messages').append(menu);
  }
  const labels={expired:'已过期',not_yet_effective:'尚未生效',superseded:'已有新版',out_of_scope:'背景不匹配',needs_college:'缺少学院',needs_cohort:'缺少年级'};
  for(const d of [...data.sources,...(data.experiences||[]),...data.excluded_sources]){
    const detail=node('details','','source');
    const title=node('summary',(d.citation?'['+d.citation+'] ':labels[d.applicability]+' · ')+d.title);
    detail.append(title,node('small',[d.kind==='policy'?'校方资料':(d.case_type||'个人经验')+' · 本机',d.published_at||'原帖日期未提供',...(d.colleges||[]),...(d.cohorts||[])].join(' · ')),node('p',d.text),link(d,'查看原文 ↗'));
    if(d.kind==='experience')detail.open=!data.local;
    box.append(detail);
  }
  if(!box.children.length)box.append(node('p','未找到相关资料。通用建议不能作为校规依据。','hint'));
}
$('#chat').onsubmit=async e=>{
  e.preventDefault();
  const input=$('#question'), text=input.value.trim();
  if(!text || $('#send').disabled)return;
  if(!$('#profile').checkValidity()){$('#profile-box').open=true;$('#profile').reportValidity();return;}
  $('#send').disabled=true;
  message('user',text); input.value='';
  const urgent=/走错|迟到|来不及/.test(text)&&/考|教室/.test(text);
  const waiting=message('assistant',urgent?'先核对正确考场，立即联系监考老师说明位置和迟到时间，不要等网页回复。正在核对规定…':'正在核对资料并整理建议…');
  waiting.scrollIntoView({block:'center'});
  try{
    const r=await api('chat',{message:text,offline:$('#offline').checked,profile:Object.fromEntries(new FormData($('#profile')))});
    waiting.remove();
    const tag=r.mode==='llm'?model:'本地查证';
    const block=message('assistant',r.answer,[...r.sources,...(r.experiences||[])],[tag,(r.elapsed_ms/1000).toFixed(1)+' 秒',r.model_error].filter(Boolean).join(' · '),r.community);
    updateProfile(r.profile); evidence(r); suggest(r.suggestions);
    block.scrollIntoView({block:'nearest'});
  }catch(err){waiting.remove();message('assistant',err.message);if(!input.value)input.value=text;}
  finally{$('#send').disabled=false;}
};
$('#question').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('#chat').requestSubmit();}};
document.querySelectorAll('[data-q]').forEach(b=>b.onclick=()=>{$('#question').value=b.dataset.q;$('#question').focus();});
$('#task-form').onsubmit=async e=>{e.preventDefault();try{await addTask($('#task-title').value);e.target.reset();}catch(err){alert(err.message);}};
$('#new-session').onclick=()=>{localStorage.removeItem('campus_session');location.reload();};
function showNotes({count,notes=[]}){
  $('#water-count').textContent=count+' 条本地笔记';
  const box=$('#notes'); box.replaceChildren();
  $('#filter-notes').value='';
  $('#filter-notes').oninput=e=>{
    const term=e.target.value.trim().toLowerCase();
    [...box.children].forEach((row,i)=>{
      const n=notes[i];
      row.hidden=![n.section,n.keywords,n.title,n.text].join(' ').toLowerCase().includes(term);
    });
  };
  for(const n of notes) {
    const detail=node('details','','source');
    const edit=node('button','编辑笔记');
    edit.type='button';
    edit.onclick=()=>{
      const form=$('#note');
      for(const input of form.elements)if(input.name)input.value=n[input.name]||'';
      form.elements.college.value=n.colleges?.[0]||'';
      form.elements.cohort.value=n.cohorts?.[0]||'';
      form.elements.text.focus();
    };
    detail.append(node('summary',n.title),node('small',[n.section,n.case_type,n.published_at].filter(Boolean).join(' · ')),node('p',n.text),link(n,'查看原帖 ↗'),edit);
    box.append(detail);
  }
}
$('#note').onsubmit=async e=>{
  e.preventDefault();
  try{
    showNotes(await api('experience',Object.fromEntries(new FormData(e.target))));
    e.target.reset();$('#note-status').textContent='已保存。下次提问即可检索。';
  }catch(err){$('#note-status').textContent='请核对水源话题链接、字段与脱敏情况。';}
};
const privacyText=$('#privacy').textContent;
let ready=false;
function privacy(){
  const offline=$('#offline').checked;
  localStorage.setItem('offline-search',offline?'yes':'no');
  $('#privacy').textContent=offline?'本轮不调用在线模型。对话保存在本机，切回在线模式前可新建对话。':ready?privacyText:'当前只使用本机资料。';
  $('#status').textContent=ready&&!offline?'ChatAnywhere · '+model:'本地查证模式';
}
async function init(){
  try {
    const r=await (await fetch('/api/health')).json();
    token=r.csrf;model=r.model;
    ready=r.llm_ready;
    $('#offline').checked=localStorage.getItem('offline-search')==='yes';
    $('#offline').onchange=privacy;
    privacy();
    const official=r.sources.filter(s=>s.kind==='policy');
    $('#coverage').textContent=new Set(official.map(d=>d.url)).size+' 份校方资料 · '+official.length+' 条摘要，含往期通知。各院培养方案尚未完整收录。';
    const [s,n]=await Promise.all([api('session'),api('experience')]);
    showNotes(n);updateProfile(s.state.profile);catalog();
    for(const h of s.state.history||[])message(h.role,h.content,h.sources,h.mode==='llm'?model:h.mode==='retrieval'?'本地查证':'',h.community);
    if(s.state.last_evidence)evidence(s.state.last_evidence);
    renderTasks(s.tasks);suggest(s.state.suggestions);
    $('#send').disabled=false;
  }catch(e){$('#status').textContent='本机服务连接失败，请刷新';}
}
init();

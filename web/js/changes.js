'use strict';
const qLangChanges=globalThis.QI18n||{t:value=>value,html:value=>value,f:(key,values)=>key.replace(/\{(\d+)\}/g,(_,index)=>String(values[index]??'')),locale:'ko-KR'};

// One window follows one chat's tracking: the server compares every snapshot of its
// folder with the copy taken when this chat started. Polling slows down while hidden.
(()=>{
  const $=id=>document.getElementById(id),t=value=>qLangChanges.t(value),f=(key,values)=>qLangChanges.f(key,values);
  const query=new URLSearchParams(location.search),host=query.get('host')||'',chat=query.get('chat')||'',label=query.get('name')||'',narrow=matchMedia('(max-width: 760px)'),CONTEXT=4;
  const escape=value=>String(value).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
  const stored=key=>{try{return localStorage.getItem(key);}catch{return null;}},remember=(key,value)=>{try{localStorage.setItem(key,value);}catch{}};
  const prefs={sync:stored('q-changes-sync')==='1',inline:stored('q-changes-inline')==='1',whole:stored('q-changes-whole')==='1',byName:stored('q-changes-order')==='name'};
  const seen=new Map(),noticed=new Map(),opened=new Set();
  let root=query.get('path')||'',chosen=query.get('exact')==='1',state=null,selected='',shown=null,fresh=new Set(),listSignature='',timer=0,polling=false,generation=0,diffGeneration=0,first=true;
  let agent={source:undefined,paths:new Set()},editsBusy=false,editsAgain=false;

  async function api(params,body){
    const response=await fetch(body?'/api/changes':'/api/changes?'+new URLSearchParams({host,chat,...params}),{credentials:'same-origin',cache:'no-store',
      ...(body&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({host,chat,...body})})});
    const text=await response.text();let data=null;try{data=JSON.parse(text);}catch{}
    if(response.status===401)throw new Error(t('로그인이 필요해요. 원래 창에서 다시 로그인해 주세요.'));
    if(!response.ok||!data)throw new Error(t(data?.error||text||'변경 내용을 불러오지 못했어요.'));
    return data;
  }
  const clock=(seconds,exact)=>new Date(seconds*1000).toLocaleTimeString(qLangChanges.locale,exact?{hour:'2-digit',minute:'2-digit',second:'2-digit'}:{hour:'2-digit',minute:'2-digit'});
  // Deleted files have no modification time, so they use the moment this window noticed them.
  const when=file=>file.time??noticed.get(file.path)??null;
  const stamp=seconds=>{const date=new Date(seconds*1000);return date.toDateString()===new Date().toDateString()?clock(seconds):date.toLocaleDateString(qLangChanges.locale,{month:'numeric',day:'numeric'})+' '+clock(seconds);};
  const exact=seconds=>new Date(seconds*1000).toLocaleString(qLangChanges.locale);
  const ordered=files=>prefs.byName?files:[...files].sort((a,b)=>(when(b)??-1)-(when(a)??-1)||a.path.localeCompare(b.path));
  const size=bytes=>bytes==null?'':bytes<1024?bytes+' B':bytes<1048576?(bytes/1024).toFixed(1)+' KB':(bytes/1048576).toFixed(1)+' MB';
  const statusName=status=>t({A:'추가됨',M:'수정됨',D:'삭제됨',T:'형식 바뀜'}[status]||'바뀜');
  function live(text,error=false){$('changes-state').textContent=text;$('changes-light').classList.toggle('is-error',error);$('changes-light').classList.toggle('is-live',!error&&!!state?.tracking);}
  const notice=(text,action='')=>'<p class="changes-message">'+escape(text)+(action?'<br><button type="button" data-action="'+action+'">'+escape(t('추적 시작'))+'</button>':'')+'</p>';
  function message(text,action=''){shown=null;$('changes-view').innerHTML=notice(text,action);}

  async function begin(reset=false){
    const mine=++generation;clearTimeout(timer);live(t(reset?'기준을 다시 잡는 중…':'추적 준비 중…'));
    try{
      const data=await api(null,{action:reset?'reset':'start',path:root,...(chosen&&{exact:true})});if(mine!==generation)return;
      seen.clear();noticed.clear();first=true;selected='';shown=null;listSignature='';agent={source:undefined,paths:new Set()};message(t('왼쪽에서 파일을 고르면 처음과 지금을 비교해 보여 줘요.'));apply(data);
    }catch(error){if(mine===generation)stopped(error.message);}
  }
  async function poll(){
    clearTimeout(timer);if(!state?.tracking||polling)return;
    polling=true;const mine=generation;
    try{const data=await api({root});if(mine===generation)apply(data);}
    catch(error){if(mine===generation)live(error.message,true);}
    finally{polling=false;if(mine===generation)schedule();}
  }
  function schedule(delay){clearTimeout(timer);if(state?.tracking)timer=setTimeout(poll,delay??(document.hidden?10000:prefs.sync?1500:3000));}
  function stopped(error=''){
    clearTimeout(timer);state={tracking:false,root};seen.clear();noticed.clear();selected='';listSignature='';agent={source:undefined,paths:new Set()};renderList();heading(null);
    message(error||t('변경 추적이 꺼져 있어요.'),'restart');live(error||t('추적이 꺼져 있어요.'),!!error);$('changes-reset').disabled=$('changes-stop').disabled=true;
  }

  function apply(data){
    state=data;root=data.root||root;
    if(!data.tracking){stopped();return;}
    $('changes-root').textContent='\u200e'+root;$('changes-root').title=root;$('changes-since').textContent=f('{0}부터 추적',[clock(data.started)]);
    document.title=f('변경 추적 · {0}',[label||root.split('/').filter(Boolean).pop()||root])+' · Q tmux';
    // A file counts as changed when its content id differs from the previous poll.
    const changed=[],present=new Set();
    for(const file of data.files){
      present.add(file.path);const signature=file.status+' '+(file.new||''),before=seen.get(file.path);
      if(before===signature)continue;seen.set(file.path,signature);
      if(!first){changed.push({file,previous:before?before.slice(2):file.old||''});noticed.set(file.path,Date.now()/1000);}
    }
    for(const path of [...seen.keys()])if(!present.has(path)){seen.delete(path);noticed.delete(path);}
    fresh=new Set(changed.map(item=>item.file.path));if(first||changed.length)edits();first=false;renderList();
    live(f('실시간 확인 중 · {0}',[clock(Date.now()/1000,true)]));
    const current=data.files.find(file=>file.path===selected),own=changed.find(item=>item.file.path===selected);
    if(prefs.sync&&changed.length){
      // Follow the file the agent touched last and jump to the lines that just changed.
      const target=changed.reduce((a,b)=>(when(b.file)||0)>(when(a.file)||0)?b:a);
      select(target.file.path,{previous:target.previous,follow:true});
    }else if(selected&&!current){shown=null;heading(null);message(t('이 파일은 이제 처음 상태와 같아요.'));}
    else if(own)select(selected,{previous:own.previous,keep:true});
    else if(!selected&&data.files.length&&!narrow.matches)select(ordered(data.files)[0].path);
    $('changes-reset').disabled=$('changes-stop').disabled=false;schedule();
  }

  async function edits(){
    // Marks files this chat's agent changed with its own edit tools; shell edits stay unmarked.
    if(!chat||!state?.tracking)return;
    if(editsBusy){editsAgain=true;return;}
    editsBusy=true;const mine=generation;
    try{
      const response=await fetch('/api/panes/'+encodeURIComponent(chat)+'/edits?'+new URLSearchParams({since:state.started}),{credentials:'same-origin',cache:'no-store'});
      const data=response.ok?await response.json():null;
      if(data&&mine===generation){agent={source:data.source||null,paths:new Set(data.paths||[])};listSignature='';renderList();const current=state.files.find(file=>file.path===selected);if(current)heading(current);}
    }catch{}
    finally{editsBusy=false;if(editsAgain){editsAgain=false;edits();}}
  }
  const ours=file=>agent.paths.has((root.endsWith('/')?root:root+'/')+file.path);
  function renderList(){
    const files=state?.tracking?state.files:[],signature=JSON.stringify([files.map(file=>[file.path,file.status,file.new,file.added,file.deleted,when(file)]),state?.omitted,prefs.byName]);
    $('changes-count').textContent=files.length?files.length+(state.omitted?'+':''):'';
    $('changes-total').innerHTML=files.length?'<span class="plus">+'+state.added+'</span> <span class="minus">−'+state.deleted+'</span>':'';
    $('changes-empty').hidden=!state?.tracking||!!files.length;
    const tag=$('changes-agent');tag.hidden=!chat||agent.source===undefined||!state?.tracking;
    tag.textContent=agent.source?f('이 에이전트 {0}',[files.filter(ours).length]):t('에이전트 기록 없음');
    tag.title=agent.source?t('● 표시는 이 채팅의 에이전트가 편집 도구로 고친 파일이에요. 셸 명령으로 고친 파일에는 붙지 않아요.'):t('이 채팅에서 Claude나 Codex 대화 기록을 찾지 못해 표시를 붙이지 않았어요.');
    $('changes-order').hidden=!files.length;$('changes-order').textContent=t(prefs.byName?'이름순':'최근순');
    $('changes-order').title=t(prefs.byName?'경로 이름 순서로 보여 줘요. 누르면 최근에 바뀐 파일이 위로 와요.':'최근에 바뀐 파일이 위에 와요. 누르면 경로 이름 순서로 바뀌어요.');
    if(signature===listSignature)return;listSignature=signature;
    $('changes-files').innerHTML=ordered(files).map(file=>{
      const slash=file.path.lastIndexOf('/'),name=file.path.slice(slash+1),dir=slash>0?file.path.slice(0,slash):'';
      const numbers=file.large?'<span class="size">'+escape(size(file.size??file.before_size))+'</span>':file.binary?'<span class="size">bin</span>':(file.added?'<span class="plus">+'+file.added+'</span>':'')+(file.deleted?'<span class="minus">−'+file.deleted+'</span>':'');
      const time=when(file);
      return '<button type="button" role="option" class="file status-'+escape(file.status)+(fresh.has(file.path)?' is-fresh':'')+(ours(file)?' is-agent':'')+'" data-path="'+escape(file.path)+'" title="'+escape(statusName(file.status)+' · '+file.path+(time!=null?' · '+exact(time):'')+(ours(file)?' · '+t('이 에이전트가 고침'):''))+'"><span class="agent" aria-hidden="true">●</span><span class="name">'+escape(name)+'</span><span class="dir">'+escape(dir)+'</span><span class="stat">'+numbers+'</span><span class="when">'+(time!=null?escape(stamp(time)):'')+'</span><span class="badge">'+escape(file.status)+'</span></button>';
    }).join('')+(state?.omitted?'<p class="changes-more">'+escape(f('그 밖에 {0}개 파일이 더 바뀌었어요.',[state.omitted]))+'</p>':'');
    markSelected();
  }
  function markSelected(){for(const button of $('changes-files').querySelectorAll('[data-path]')){const active=button.dataset.path===selected;button.classList.toggle('is-selected',active);button.setAttribute('aria-selected',String(active));}}
  function heading(file){
    $('changes-file').textContent=file?file.path:'';
    const time=file&&when(file);
    $('changes-file-stat').innerHTML=file?'<span>'+escape(statusName(file.status))+'</span>'+(time!=null?'<span class="when" title="'+escape(exact(time))+'">'+escape(clock(time,true))+'</span>':'')+(ours(file)?'<span class="agent-tag">'+escape(t('이 에이전트'))+'</span>':'')+(file.added?'<span class="plus">+'+file.added+'</span>':'')+(file.deleted?'<span class="minus">−'+file.deleted+'</span>':''):'';
  }

  async function select(path,{previous='',follow=false,keep=false}={}){
    const file=state?.files.find(item=>item.path===path);if(!file)return;
    if(selected!==path){selected=path;opened.clear();}
    markSelected();document.body.classList.add('show-diff');
    // The heading changes together with the comparison it describes.
    const mine=++diffGeneration;
    if(file.large||file.binary)heading(file);
    if(file.large){message(file.before_size!=null&&file.size!=null?f('큰 파일이라 내용 비교를 생략했어요. 크기: {0} → {1}',[size(file.before_size),size(file.size)]):t('큰 파일이거나 읽을 수 없는 파일이라 내용 비교를 생략했어요.'));return;}
    if(file.binary){message(t('바이너리 파일이라 내용을 비교할 수 없어요.'));return;}
    try{
      const data=await api({root,tree:state.tree,file:path,blob:file.new,previous});
      if(mine!==diffGeneration)return;
      const top=$('changes-view').scrollTop;
      shown={path,data,rows:colored(parse(data.diff),path),recent:recentLines(data.recent)};heading(file);render();
      if(keep&&!follow)$('changes-view').scrollTop=top;else reveal(follow);
    }catch(error){if(mine===diffGeneration){heading(file);message(error.message);}}
  }
  function recentLines(ranges){const lines=new Set();for(const [line,count] of ranges||[])for(let n=0;n<Math.max(1,count)&&lines.size<5000;n++)lines.add(Math.max(1,line)+n);return lines;}
  function reveal(follow){
    const view=$('changes-view'),target=follow&&view.querySelector('tr.is-recent')||view.querySelector('td.del,td.add');
    if(target)target.scrollIntoView({block:'center'});else view.scrollTop=0;
  }

  function parse(text){
    // git prints one hunk with the whole file as context; partial diffs keep their hunks.
    const rows=[];let oldLine=0,newLine=0,body=false;
    for(const line of text.split('\n')){
      const hunk=/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
      if(hunk){if(rows.length)rows.push({type:'gap'});oldLine=+hunk[1];newLine=+hunk[2];body=true;continue;}
      if(!body)continue;
      if(line[0]==='+')rows.push({type:'add',newNo:newLine++,text:line.slice(1)});
      else if(line[0]==='-')rows.push({type:'del',oldNo:oldLine++,text:line.slice(1)});
      else if(line[0]===' ')rows.push({type:'ctx',oldNo:oldLine++,newNo:newLine++,text:line.slice(1)});
    }
    return rows;
  }
  function colored(rows,path){
    // Old and new sides are colored as separate streams so a block comment opened on one side does not leak into the other.
    const syntax=globalThis.QSyntax,first=rows.find(row=>row.type!=='gap'),lang=syntax&&first?syntax.language(path,first.text):'';
    if(!lang||rows.reduce((total,row)=>total+(row.text?.length||0),0)>2000000)return rows;
    let before=null,after=null;
    for(const row of rows){
      if(row.type==='gap'){before=after=null;continue;}
      if(row.type!=='add'){const result=syntax.line(lang,row.text,before);before=result.state;if(row.type==='del')row.tokens=result.tokens;}
      if(row.type!=='del'){const result=syntax.line(lang,row.text,after);after=result.state;row.tokens=result.tokens;}
    }
    return rows;
  }
  function paint(row,from=0,to=0){
    // Wraps characters from..to in <mark> without breaking the syntax spans around them.
    let html='',at=0;
    const piece=(text,kind)=>text?(kind?'<span class="syn-'+kind+'">'+escape(text)+'</span>':escape(text)):'';
    for(const {text,kind} of row.tokens||[{text:row.text,kind:''}]){
      const start=Math.min(Math.max(from-at,0),text.length),end=Math.min(Math.max(to-at,0),text.length);
      html+=piece(text.slice(0,start),kind)+(end>start?'<mark>'+piece(text.slice(start,end),kind)+'</mark>':'')+piece(text.slice(Math.max(start,end)),kind);
      at+=text.length;
    }
    return html;
  }
  function folded(rows,recent){
    if(prefs.whole)return rows;
    const keep=new Uint8Array(rows.length);
    rows.forEach((row,index)=>{if(row.type!=='ctx'||recent.has(row.newNo))for(let n=Math.max(0,index-CONTEXT);n<=Math.min(rows.length-1,index+CONTEXT);n++)keep[n]=1;});
    const result=[];
    for(let index=0;index<rows.length;){
      if(keep[index]||opened.has(index)){result.push(rows[index++]);continue;}
      let end=index;while(end<rows.length&&!keep[end]&&!opened.has(end))end++;
      result.push({type:'fold',start:index,end});index=end;
    }
    return result;
  }
  function marks(left,right){
    // Highlight the changed middle of a replaced line, as VS Code does for small edits.
    if(!left||!right)return [left?paint(left):null,right?paint(right):null];
    const before=left.text,after=right.text;
    let start=0,end=0;while(start<before.length&&start<after.length&&before[start]===after[start])start++;
    while(end<before.length-start&&end<after.length-start&&before[before.length-1-end]===after[after.length-1-end])end++;
    if(!start&&!end||before.length+after.length-2*(start+end)>.8*(before.length+after.length))return [paint(left),paint(right)];
    return [paint(left,start,before.length-end),paint(right,start,after.length-end)];
  }
  function render(){
    if(!shown)return;
    const {data,recent}=shown,rows=folded(shown.rows,recent),inline=prefs.inline||narrow.matches,columns=inline?3:4;
    if(!shown.rows.length){$('changes-view').innerHTML=notice(/^Binary files/m.test(data.diff)?t('바이너리 파일이라 내용을 비교할 수 없어요.'):/^old mode/m.test(data.diff)?t('내용은 같고 파일 권한만 바뀌었어요.'):t('보여 줄 내용 변화가 없어요.'));return;}
    const number=(value,kind='')=>'<td class="num'+(kind?' '+kind:'')+'">'+(value??'')+'</td>',code=(html,kind='')=>'<td class="code'+(kind?' '+kind:'')+'">'+(html??'')+'</td>';
    const recentClass=row=>row&&recent.has(row.newNo)?' class="is-recent"':'',blank='<td class="num empty"></td><td class="empty"></td>';
    let html=(data.partial?'<p class="changes-note">'+escape(t('파일이 커서 바뀐 곳 근처만 보여 줘요.'))+'</p>':'')+'<table class="diff '+(inline?'inline':'split')+'"><colgroup><col class="num">'+(inline?'<col class="num"><col>':'<col><col class="num"><col>')+'</colgroup><tbody>';
    for(let index=0;index<rows.length;){
      const row=rows[index];
      if(row.type==='fold'){html+='<tr class="fold"><td colspan="'+columns+'"><button type="button" data-fold="'+row.start+'" data-end="'+row.end+'">⋯ '+escape(f('같은 줄 {0}개 펼치기',[row.end-row.start]))+'</button></td></tr>';index++;continue;}
      if(row.type==='gap'){html+='<tr class="fold"><td colspan="'+columns+'"><span>⋯</span></td></tr>';index++;continue;}
      if(row.type==='ctx'){const text=paint(row);html+='<tr'+recentClass(row)+'>'+(inline?number(row.oldNo)+number(row.newNo)+code(text):number(row.oldNo)+code(text)+number(row.newNo)+code(text))+'</tr>';index++;continue;}
      const removed=[],added=[];while(rows[index]?.type==='del')removed.push(rows[index++]);while(rows[index]?.type==='add')added.push(rows[index++]);
      const pairs=Array.from({length:Math.max(removed.length,added.length)},(_,n)=>marks(removed[n],added[n]));
      if(inline){
        removed.forEach((row,n)=>{html+='<tr>'+number(row.oldNo,'del')+number('','del')+code(pairs[n][0],'del')+'</tr>';});
        added.forEach((row,n)=>{html+='<tr'+recentClass(row)+'>'+number('','add')+number(row.newNo,'add')+code(pairs[n][1],'add')+'</tr>';});
      }else pairs.forEach(([left,right],n)=>{html+='<tr'+recentClass(added[n])+'>'+(removed[n]?number(removed[n].oldNo,'del')+code(left,'del'):blank)+(added[n]?number(added[n].newNo,'add')+code(right,'add'):blank)+'</tr>';});
    }
    $('changes-view').innerHTML=html+'</tbody></table>';
  }

  $('changes-host').textContent=host;$('changes-chat').textContent=label;$('changes-chat').hidden=!label;
  $('changes-files').addEventListener('click',event=>{const button=event.target.closest('[data-path]');if(button)select(button.dataset.path);});
  $('changes-view').addEventListener('click',event=>{
    const fold=event.target.closest('[data-fold]');
    if(fold&&shown){const top=$('changes-view').scrollTop;for(let n=+fold.dataset.fold;n<+fold.dataset.end;n++)opened.add(n);render();$('changes-view').scrollTop=top;}
    if(event.target.closest('[data-action=restart]'))begin();
  });
  for(const [id,key] of [['changes-sync','sync'],['changes-inline','inline'],['changes-whole','whole']]){
    $(id).checked=prefs[key];
    $(id).addEventListener('change',()=>{prefs[key]=$(id).checked;remember('q-changes-'+key,prefs[key]?'1':'0');if(key==='sync')schedule(0);else{render();reveal(false);}});
  }
  $('changes-order').addEventListener('click',()=>{prefs.byName=!prefs.byName;remember('q-changes-order',prefs.byName?'name':'time');renderList();});
  $('changes-reset').addEventListener('click',()=>{if(confirm(t('지금까지 기록한 변경을 지우고 지금 상태를 새 기준으로 삼을까요?')))begin(true);});
  $('changes-stop').addEventListener('click',async()=>{
    if(!confirm(t('변경 추적을 끝낼까요? 기록한 변경 내용이 지워져요.')))return;
    const mine=++generation;clearTimeout(timer);
    try{await api(null,{action:'stop',root});if(mine===generation)stopped();}catch(error){if(mine===generation){live(error.message,true);schedule();}}
  });
  // The divider between the file list and the comparison sets the list width; it is kept per browser.
  const resizer=$('changes-resizer'),main=document.querySelector('.changes-main');
  function width(value,save=false){
    const limit=Math.max(180,main.clientWidth-260),clamped=value==null?null:Math.round(Math.min(limit,Math.max(180,value)));
    if(clamped==null)main.style.removeProperty('--list-width');else main.style.setProperty('--list-width',clamped+'px');
    if(save)remember('q-changes-list-width',clamped==null?'':String(clamped));
  }
  resizer.addEventListener('pointerdown',event=>{
    event.preventDefault();resizer.setPointerCapture(event.pointerId);resizer.classList.add('is-dragging');document.body.classList.add('is-resizing');
    const left=main.getBoundingClientRect().left,move=moved=>width(moved.clientX-left);
    const end=()=>{resizer.removeEventListener('pointermove',move);resizer.classList.remove('is-dragging');document.body.classList.remove('is-resizing');width(resizer.parentElement.offsetWidth,true);};
    resizer.addEventListener('pointermove',move);resizer.addEventListener('lostpointercapture',end,{once:true});
  });
  resizer.addEventListener('keydown',event=>{const step={ArrowLeft:-20,ArrowRight:20}[event.key];if(step){event.preventDefault();width(resizer.parentElement.offsetWidth+step,true);}});
  resizer.addEventListener('dblclick',()=>width(null,true));
  {const saved=+stored('q-changes-list-width');if(saved)width(saved);}
  window.addEventListener('resize',()=>{const saved=+stored('q-changes-list-width');if(saved)width(saved);});
  // The folder picker reads the same listing as the file viewer and starts a separate tracking for the chosen folder.
  const picker={dir:null,entries:[],generation:0};
  async function browse(path,offset=0){
    const mine=++picker.generation;$('picker-status').textContent=t('불러오는 중…');
    try{
      const response=await fetch('/api/files?'+new URLSearchParams({host,path,mode:'list',hidden:$('picker-hidden').checked?'1':'0',offset}),{credentials:'same-origin',cache:'no-store'});
      const text=await response.text();let data=null;try{data=JSON.parse(text);}catch{}
      if(mine!==picker.generation)return;
      if(!response.ok||!data){$('picker-status').textContent=t(data?.error||text||'폴더를 열지 못했어요.');return;}
      if(data.kind==='file'){browse(data.parent);return;}
      picker.entries=offset?picker.entries.concat(data.entries):data.entries;picker.dir=data;$('picker-input').value=data.path;$('picker-input').scrollLeft=$('picker-input').scrollWidth;
      $('picker-status').textContent=data.path===root?t('지금 추적 중인 폴더예요.'):data.capped?t('항목이 많은 폴더예요. 경로로 파일을 직접 열 수도 있어요.'):'';
      renderPicker();
    }catch(error){if(mine===picker.generation)$('picker-status').textContent=error.message;}
  }
  function renderPicker(){
    const list=$('picker-list');list.replaceChildren();
    for(const entry of picker.entries){
      const item=document.createElement(entry.folder?'button':'div'),name=document.createElement('span');
      item.className='picker-item '+(entry.folder?'folder':'file')+(entry.path===root?' is-tracked':'');item.setAttribute('role','listitem');
      name.className='name';name.textContent=entry.name+(entry.folder?'/':'');item.append(name);item.title=entry.path;
      if(entry.folder){item.type='button';item.onclick=()=>browse(entry.path);}
      else{const bytes=document.createElement('span');bytes.className='size';bytes.textContent=size(entry.bytes);item.append(bytes);}
      list.append(item);
    }
    if(!picker.entries.length)list.innerHTML='<p class="changes-empty">'+escape(t('빈 폴더예요.'))+'</p>';
    if(picker.dir.more){const more=document.createElement('button');more.type='button';more.className='picker-more';more.textContent=t('더 보기');more.onclick=()=>browse(picker.dir.path,picker.entries.length);list.append(more);}
    $('picker-choose').disabled=!picker.dir||picker.dir.path===root&&!!state?.tracking;
  }
  $('changes-pick').addEventListener('click',()=>{$('changes-picker').showModal();browse(picker.dir?.path||root);});
  $('picker-up').addEventListener('click',()=>picker.dir&&browse(picker.dir.parent));
  $('picker-home').addEventListener('click',()=>browse(''));
  $('picker-current').addEventListener('click',()=>browse(root));
  $('picker-hidden').addEventListener('change',()=>browse(picker.dir?.path||root));
  $('picker-path').addEventListener('submit',event=>{event.preventDefault();browse($('picker-input').value.trim());});
  $('picker-choose').addEventListener('click',()=>{
    if(!picker.dir)return;
    root=picker.dir.path;chosen=true;$('changes-picker').close();
    const next=new URLSearchParams(location.search);next.set('path',root);next.set('exact','1');history.replaceState(null,'','?'+next);
    begin();
  });
  $('changes-back').addEventListener('click',()=>document.body.classList.remove('show-diff'));
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)schedule(0);});
  narrow.addEventListener('change',render);
  window.addEventListener('q-language-change',()=>{listSignature='';renderList();if(shown){heading(state?.files?.find(file=>file.path===selected)||null);render();}});
  if(host&&root)begin();else stopped(t('변경을 추적할 작업 화면 정보가 없어요. 원래 창에서 다시 열어 주세요.'));
})();

const qLangInteractions=globalThis.QI18n||{t:value=>value,html:value=>value,f:(key,values)=>key.replace(/\{(\d+)\}/g,(_,index)=>String(values[index]??'')),locale:'ko-KR'};
/* Choices always describe the live pane. History and the shared draft stay intact. */
(function(root){
  'use strict';
  const node=(tag,text='',className='')=>{const result=document.createElement(tag);result.textContent=text;result.className=className;return result;};
  // Buttons for keys a CLI advertises ("Esc to cancel", "s for this session only"); English keeps the CLI's words.
  const ACTIONS={select:'선택',confirm:'확인',cancel:'취소',continue:'계속',close:'닫기',back:'뒤로','go back':'뒤로',exit:'나가기',navigate:'이동',toggle:'전환',submit:'제출',save:'저장',view:'보기',add:'추가',adjust:'조절',switch:'탭 이동',resume:'이어서',open:'열기',dismiss:'닫기',quit:'끝내기',move:'이동',complete:'자동 완성',amend:'고치기',preview:'미리보기',expand:'펼치기',browse:'둘러보기',search:'검색',filter:'필터',rename:'이름 바꾸기',delete:'삭제',copy:'복사',retry:'다시 시도',help:'도움말',new:'새로 만들기',default:'기본값으로','this session only':'이 세션만','use this session only':'이 세션만','next page':'다음 쪽','previous page':'이전 쪽','next line':'다음 줄','to tabs':'탭으로','change option':'옵션 바꾸기','focus sort/filter':'정렬·필터','transcript':'기록','comfortable view':'넓게 보기','continue without logging in':'로그인 없이 계속','go to top':'맨 위로','view all':'전체 보기'};
  const KEY_GLYPHS={up:'↑',down:'↓',left:'←',right:'→',enter:'Enter',escape:'Esc',tab:'Tab',btab:'⇧Tab',space:'Space',pageup:'PgUp',pagedown:'PgDn',backspace:'⌫',home:'Home',end:'End'};
  function keyLabel(item){
    const glyph=KEY_GLYPHS[item.key]||(item.key.startsWith('C-')?'⌃'+item.key.slice(2).toUpperCase():item.key);
    if(['up','down','left','right'].includes(item.key))return glyph;
    // Longer actions ("continue without logging in") keep the CLI's words rather than a lossy one-word label.
    const action=item.label.toLowerCase(),korean=globalThis.QI18n?.language==='ko';
    const text=korean&&(ACTIONS[action]||action.split(' ').length<=2&&ACTIONS[action.split(' ')[0]])||item.label.charAt(0).toUpperCase()+item.label.slice(1);
    return ['enter','escape'].includes(item.key)?text:glyph+' '+text;
  }
  class QuestionPanel {
    constructor({area,fetch,send,notice,changed,context=()=>[]}){Object.assign(this,{area,fetch,send,notice,changed,context});this.generation=0;this.request=0;this.pending=new Set();this.answers=new Map();this.select('');}
    select(target){this.target=target;this.generation++;this.request++;this.frame=null;this.signature='';this.area.hidden=true;this.area.replaceChildren();}
    async poll(){
      const target=this.target,generation=this.generation,request=++this.request;if(!target||this.pending.has(target))return;
      try{const data=await this.fetch(`/api/panes/${encodeURIComponent(target)}/interaction`);
        if(target!==this.target||generation!==this.generation||request!==this.request)return;this.render(data.interaction);
      }catch{if(target===this.target&&generation===this.generation&&request===this.request)this.render(null);}
    }
    render(frame){
      if(frame){
        const normalized=text=>(text||'').replace(/\s+/g,' ').trim();
        const questions=this.context().flatMap(item=>item.question?.questions||[]);
        const question=[...questions].reverse().find(q=>normalized(q.prompt)===normalized(frame.title)&&q.options.every(option=>frame.options.some(item=>normalized(item.label)===normalized(option.label))));
        if(question)frame={...frame,options:frame.options.map(item=>{const rich=question.options.find(option=>normalized(option.label)===normalized(item.label));return rich?{...item,description:rich.description||item.description,preview:rich.preview}:item})};
      }
      const signature=JSON.stringify(frame);if(signature===this.signature)return;
      const collapsed=this.area.querySelector('details')?.open===false,sameQuestion=this.frame?.title===frame?.title;
      const descriptions=!sameQuestion||this.area.querySelector('.question-description-toggle')?.getAttribute('aria-expanded')!=='false';
      const answerKey=this.target+':'+frame?.title,editing=sameQuestion&&this.area.querySelector('.question-answer')?.hidden===false;
      const focused=sameQuestion&&document.activeElement===this.area.querySelector('.question-answer textarea,.question-answer input'),selection=focused?[document.activeElement.selectionStart,document.activeElement.selectionEnd]:null;
      const scroll=sameQuestion?(this.area.querySelector('.question-content')?.scrollTop||0):0;
      const previews=new Set(sameQuestion?[...this.area.querySelectorAll('.reader-question-preview[open]')].map(item=>item.dataset.readerKey):[]);
      this.frame=frame;this.signature=signature;this.area.hidden=!frame;if(!frame){this.area.replaceChildren();return;}
      const review=frame.kind==='review',details=node('details','','question-box');details.open=!(collapsed&&sameQuestion);details.classList.toggle('show-descriptions',descriptions);
      const status=frame.permission_kind==='workspace'?'폴더 신뢰 확인':frame.permission_kind==='plan'?'계획 승인':frame.purpose==='permission'?'실행 승인 확인':frame.purpose==='model'?'모델·추론 수준 선택':frame.purpose==='login'?'로그인':frame.purpose==='menu'?'메뉴 선택':frame.purpose==='prompt'?'확인 요청':frame.kind==='panel'?'화면 조작':review?'답변 확인':frame.kind==='input'?'답변 입력':'답변 선택';
      const summary=node('summary');summary.append(node('span',qLangInteractions.t(status),'question-status'));
      const steps=frame.tabs.replace(/[←→☐☑☒✔✓]/g,' ').trim().split(/\s{2,}/).map(text=>text.trim()==='Submit'?qLangInteractions.t('확인'):text.trim()).filter(Boolean);
      summary.append(node('span',steps.join(' / ')||(frame.progress||'').replace(/^Question /,qLangInteractions.t('질문 '))||(frame.kind==='multi'?qLangInteractions.t('여러 개 선택'):frame.options.length?frame.options.length+qLangInteractions.t('개 선택지'):qLangInteractions.t('입력 대기')),'question-progress'));details.append(summary);
      const body=node('div','','question-body'),content=node('div','','question-content');
      if(frame.effort){
        const effort=node('div','','question-effort');effort.append(node('span',qLangInteractions.t('추론 수준')),node('strong',frame.effort.level));
        if(frame.effort.note)effort.append(node('small',frame.effort.note==='default'?qLangInteractions.t('기본값'):frame.effort.note));
        effort.setAttribute('aria-live','polite');body.append(effort);
      }
      // Full-width dashed rules around a command would wrap in a narrow panel; the box already separates it.
      const unruled=text=>text.split('\n').filter(line=>!/^[\s╌─━┄┈┉═-]{8,}$/.test(line.replace(/\x1b\[[0-9;:]*m/g,''))).join('\n');
      if(frame.context){const request=node('details','','question-request');request.open=true;request.append(node('summary',qLangInteractions.t('요청 내용')),frame.context_ansi&&root.TmuxReader?.renderAnsi?TmuxReader.renderAnsi(unruled(frame.context_ansi),'question-review question-ansi'):node('pre',unruled(frame.context),'question-review'));content.append(request);}
      // Sign-in screens: open or copy the link and the one-time code instead of reading wrapped URLs.
      for(const url of frame.links||[]){
        const row=node('div','','question-link'),open=node('a',qLangInteractions.t('브라우저에서 열기'),'question-link-open');open.href=url;open.target='_blank';open.rel='noopener noreferrer';
        row.append(node('span',new URL(url).host,'question-link-host'),open,this.copyButton(url,'링크 복사'));content.append(row);
      }
      for(const code of frame.codes||[]){const row=node('div','','question-link');row.append(node('code',code,'question-code'),this.copyButton(code,'코드 복사'));content.append(row);}
      if(!review&&frame.options.length&&frame.selected!==null){
        content.append(node('p',frame.title,'question-title'));
        const options=node('div','','question-options');
        frame.options.forEach((item,index)=>{
          const button=node('button','','question-option');button.type='button';button.dataset.choice=item.number;button.setAttribute('aria-current',String(index===frame.selected));
          if(frame.kind==='multi'){button.dataset.multiple='true';button.setAttribute('aria-pressed',String(item.checked));}
          // Codex writes its shortcut into the label, e.g. "Yes, proceed (y)"; show it once as a key badge.
          const indicator=node('span','','question-index');indicator.setAttribute('aria-hidden','true');const name=node('strong',item.hotkey?item.label.replace(/\s*\((?:[a-z]|esc)\)$/,''):item.label);
          if(item.current)name.append(node('span',qLangInteractions.t('현재'),'question-current'));
          if(item.hotkey)name.append(node('kbd',item.hotkey==='esc'?'Esc':item.hotkey,'question-hotkey'));
          button.append(indicator,name);
          if(item.description)button.append(node('small',item.description));button.addEventListener('click',()=>{if(item.number===frame.custom_choice){editor.hidden=false;confirm.textContent=qLangInteractions.t('답변 제출');field.focus();}else this.act({choice:item.number});});
          if(item.preview){const row=node('div','','question-option-row');row.append(button,TmuxReader.questionPreview(item.preview,'live:'+frame.title+':'+item.number));options.append(row);}else options.append(button);
        });content.append(options);
        if(frame.overflow)content.append(node('p',frame.overflow+qLangInteractions.t(' · ↑↓로 더 보기'),'question-model-overflow'));
      }else{
        if(review)content.append(node('p',qLangInteractions.t('선택한 답변을 확인해 주세요.'),'question-title'));
        // A sign-in screen's wrapped URL rows are replaced by the link buttons above.
        const text=frame.text.split('\n').filter(line=>line.trim()!==frame.tabs&&!/^(?:Review your answers|Ready to submit your answers\?)$/.test(line.trim())&&!(review&&/^\s*[❯›>]?\s*\d+[.)]\s+(?:Submit answers|Cancel)\s*$/.test(line))&&!(frame.purpose==='login'&&(/https?:\/\/|Paste .*code here/i.test(line)||(frame.links||[]).length&&/^\s*[\w%~:/?#@!$&()*+,;=.-]{8,}\s*$/.test(line)||(frame.codes||[]).includes(line.trim())))).map(line=>line.replace(/^\s*[│┃]\s*/, '')).join('\n').trim();
        if(text)content.append(node('pre',text,'question-review'));
      }
      // Panels take one line (paths, searches, sign-in codes); questions take free text.
      const line=!!frame.input,editor=node('div','','question-answer'),label=node('label',qLangInteractions.t(frame.purpose==='login'?'로그인 코드':line?'입력':'직접 답변')),field=node(line?'input':'textarea');
      editor.hidden=!(frame.kind==='input'||editing||line);field.placeholder=qLangInteractions.t(frame.purpose==='login'?'브라우저에 표시된 코드':'답변을 입력하세요…');
      if(line){field.type=frame.input.secret?'password':'text';field.autocomplete='off';field.autocapitalize='off';field.spellcheck=false;field.setAttribute('enterkeyhint',frame.input.submit?'done':'search');}else field.rows=3;
      if(!frame.input?.secret)field.value=this.answers.get(answerKey)||'';label.append(field);editor.append(label,node('small',qLangInteractions.t(line?frame.input.submit?'Enter 보내기':'Enter 입력':'Enter 제출 · Shift+Enter 줄바꿈')));
      field.addEventListener('input',()=>{if(!frame.input?.secret)this.answers.set(answerKey,field.value);});
      const submitAnswer=async()=>{const answer=field.value;if(!answer.trim()){field.focus();return;}if(frame.input?.secret)field.value='';if(await this.act({answer})){this.answers.delete(answerKey);if(line)field.value='';}};
      field.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing&&event.keyCode!==229){event.preventDefault();event.stopPropagation();submitAnswer();}});
      if(frame.custom_choice!==undefined||frame.kind==='input'||line)content.append(editor);
      // Permission prompts accept a note on Yes or No (Tab to amend).
      const no=frame.amend&&frame.options.find(item=>/^No\b/i.test(item.label)),note=node('div','','question-answer question-note'),noteField=node('textarea');
      if(frame.amend){
        note.hidden=true;noteField.rows=2;noteField.placeholder=qLangInteractions.t('Claude에게 덧붙일 지시');const noteLabel=node('label',qLangInteractions.t('지시를 붙여 답하기'));noteLabel.append(noteField);
        const send=(choice)=>{const text=noteField.value;if(!text.trim()){noteField.focus();return;}this.act({choice,note:text}).then(done=>{if(done)noteField.value='';});};
        const buttons=node('div','','question-note-actions'),allow=node('button',qLangInteractions.t('허용하고 지시'),'quiet'),deny=node('button',qLangInteractions.t('거절하고 지시'),'quiet');
        allow.type=deny.type='button';allow.addEventListener('click',()=>send(frame.options[0].number));deny.addEventListener('click',()=>send(no.number));deny.hidden=!no;
        buttons.append(allow,deny);note.append(noteLabel,buttons);content.append(note);
      }
      const controls=node('div','','question-navigation'),navigation=node('div','','question-nav-group'),confirmation=node('div','','question-nav-group');
      const add=(parent,label,key,action={key},className='quiet')=>{const button=node('button',label,className);button.type='button';button.dataset.questionKey=key;button.addEventListener('click',()=>this.act(action));parent.append(button);return button;};
      const actions=/Submit/.test(frame.tabs)?[[qLangInteractions.t('← 이전 질문'),'left'],[qLangInteractions.t('다음 질문 →'),'right']]:[];
      for(const [label,key] of actions){const button=add(navigation,key==='left'?qLangInteractions.t('이전'):qLangInteractions.t('다음'),key);button.setAttribute('aria-label',label.replace(/[←→]/g,'').trim());}
      if(frame.chat_choice!==undefined)add(navigation,qLangInteractions.t('질문에 대해 대화'),'chat',{choice:frame.chat_choice});
      if(frame.kind!=='panel'&&!review&&frame.navigation_axis!=='horizontal'&&(frame.purpose==='model'||frame.selected===null||frame.options.length<2||frame.overflow)){add(navigation,'↑','up');add(navigation,'↓','down');}
      // Keys the dialog itself advertises (tabs, s for this session, Ctrl+…); lists already have select/cancel.
      const listKeys=new Set(frame.kind==='panel'?[]:['enter','escape','up','down','space']);
      for(const item of (frame.keys||[]).filter(item=>!listKeys.has(item.key)&&!(frame.kind==='panel'&&['enter','escape'].includes(item.key)))){const button=add(navigation,keyLabel(item),item.key);button.title=item.label;}
      if(frame.amend){const button=node('button',qLangInteractions.t('지시 추가'),'quiet');button.type='button';button.setAttribute('aria-expanded','false');button.addEventListener('click',()=>{note.hidden=!note.hidden;button.setAttribute('aria-expanded',String(!note.hidden));if(!note.hidden)noteField.focus();});navigation.append(button);}
      if(frame.purpose==='model'&&(frame.effort?.adjustable||/effort.*←|←.*effort/i.test(frame.text))){add(navigation,qLangInteractions.t('추론 −'),'left');add(navigation,qLangInteractions.t('추론 +'),'right');}
      if(frame.toggle){const toggle=add(navigation,frame.toggle.label+' '+(frame.toggle.value?'On':'Off'),frame.toggle.key);toggle.setAttribute('aria-pressed',String(frame.toggle.value));}
      if(!review&&frame.options.some(item=>item.description)){
        const button=node('button',qLangInteractions.t('설명'),'quiet question-description-toggle');button.type='button';button.setAttribute('aria-expanded',String(descriptions));button.setAttribute('aria-label',descriptions?qLangInteractions.t('선택지 설명 접기'):qLangInteractions.t('선택지 설명 보기'));
        button.addEventListener('click',()=>{const open=!details.classList.contains('show-descriptions');details.classList.toggle('show-descriptions',open);button.setAttribute('aria-expanded',String(open));button.setAttribute('aria-label',open?qLangInteractions.t('선택지 설명 접기'):qLangInteractions.t('선택지 설명 보기'));});navigation.append(button);
      }
      let confirm=null;
      if(frame.kind==='panel'){
        const escape=(frame.keys||[]).find(item=>item.key==='escape'),enter=(frame.keys||[]).find(item=>item.key==='enter');
        if(escape)add(confirmation,keyLabel(escape),'escape');
        if(enter)confirm=add(confirmation,keyLabel(enter),'enter',{key:'enter'},'question-confirm');
      }else{
        const submit=review&&frame.options.find(item=>/^Submit answers$/i.test(item.label)),cancel=review&&frame.options.find(item=>/^Cancel$/i.test(item.label));
        add(confirmation,qLangInteractions.t('취소'),'escape',cancel?{choice:cancel.number}:{key:'escape'});
        // Newer multi-select questions toggle with Enter and submit from their own row.
        confirm=add(confirmation,frame.kind==='multi'?qLangInteractions.t('선택 완료'):review||frame.selected===null||editing?qLangInteractions.t('답변 제출'):qLangInteractions.t('선택'),'enter',submit?{choice:submit.number}:frame.kind==='multi'&&frame.submit_row?{key:'submit'}:frame.purpose==='model'&&frame.selected!==null?{choice:frame.options[frame.selected].number}:{key:'enter'},'question-confirm');
      }
      confirm?.addEventListener('click',event=>{if(!editor.hidden&&(!line||field.value.trim())){event.stopImmediatePropagation();submitAnswer();}},true);
      controls.append(navigation,confirmation);body.append(content,controls);details.append(body);this.area.replaceChildren(details);
      for(const preview of this.area.querySelectorAll('.reader-question-preview'))if(previews.has(preview.dataset.readerKey))preview.open=true;
      details.addEventListener('toggle',()=>requestAnimationFrame(()=>TmuxReader.fitTables(this.area)),true);
      content.scrollTop=scroll;TmuxReader?.fitTables(this.area);this.disable();if(focused){field.focus({preventScroll:true});field.setSelectionRange(...selection);}
    }
    copyButton(value,label){
      const button=node('button',qLangInteractions.t(label),'quiet question-copy');button.type='button';
      button.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(value);}catch{const field=node('textarea');field.value=value;document.body.append(field);field.select();document.execCommand('copy');field.remove();}button.textContent=qLangInteractions.t('복사했어요');setTimeout(()=>{button.textContent=qLangInteractions.t(label);},1600);});
      return button;
    }
    disable(){const pending=this.pending.has(this.target);this.area.setAttribute('aria-busy',String(pending));for(const button of this.area.querySelectorAll('button,textarea,input'))button.disabled=pending;}
    async act(action){
      const target=this.target,frame=this.frame;if(!target||!frame||this.pending.has(target))return;
      this.pending.add(target);this.request++;this.disable();
      try{await this.send({type:'interaction',token:frame.token,...action,request_id:crypto.randomUUID()},target);return true;}
      catch(error){this.notice(error.message);}
      finally{this.pending.delete(target);if(this.target===target){this.disable();await this.poll();this.changed?.();}}
    }
  }
  root.QuestionPanel=QuestionPanel;
})(globalThis);

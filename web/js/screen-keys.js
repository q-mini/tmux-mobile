const qLangScreenKeys=globalThis.QI18n||{t:value=>value,html:value=>value,f:(key,values)=>key.replace(/\{(\d+)\}/g,(_,index)=>String(values[index]??'')),locale:'ko-KR'};
/* Phone keys for full-screen programs. vim gets keys for its current mode and the
   composer becomes its command line; every key goes only to the selected pane. */
(function(root){
  'use strict';
  const node=(tag,text='',className='')=>{const result=document.createElement(tag);result.textContent=text;result.className=className;return result;};
  const VIM=/^(?:n?vim?|vi|view|vimdiff|rvim|vim\.(?:basic|tiny|nox|gtk3?))$/,PAGER=/^(?:less|more|most|man|top|htop|btop|watch)$/;
  const ESC='\x1b',CR='\r',UP='\x1b[A',DOWN='\x1b[B',RIGHT='\x1b[C',LEFT='\x1b[D';
  // [label, bytes, description]
  const KEYS={
    normal:[['i','i','입력 모드'],['a','a','커서 뒤에 입력'],['o','o','아래에 새 줄'],['u','u','되돌리기'],['⌃R','\x12','다시 실행'],['x','x','글자 삭제'],['dd','dd','줄 삭제'],['yy','yy','줄 복사'],['p','p','붙여넣기'],['/','/','찾기'],['n','n','다음 찾기'],['gg','gg','처음으로'],['G','G','끝으로'],[':w',':w'+CR,'저장'],[':wq',':wq'+CR,'저장하고 닫기'],[':q!',':q!'+CR,'저장하지 않고 닫기']],
    insert:[['Esc',ESC,'일반 모드로'],['⏎',CR,'줄바꿈'],['Tab','\t','Tab'],['⌫','\x7f','지우기']],
    visual:[['Esc',ESC,'선택 취소'],['y','y','복사'],['d','d','삭제'],['>','>','들여쓰기'],['<','<','내어쓰기']],
    command:[['Esc',ESC,'취소'],['⏎',CR,'실행'],['Tab','\t','자동 완성'],['↑',UP,'이전 명령']],
    other:[['q','q','끝내기'],['Space',' ','다음 쪽'],['b','b','이전 쪽'],['/','/','찾기'],['n','n','다음 찾기'],['Esc',ESC,'Esc'],['⏎',CR,'Enter']]
  };
  const MOVES=[['←',LEFT,'왼쪽'],['↓',DOWN,'아래'],['↑',UP,'위'],['→',RIGHT,'오른쪽'],['⇞','\x1b[5~','이전 쪽'],['⇟','\x1b[6~','다음 쪽']];
  const LABELS={normal:'NORMAL',insert:'INSERT',visual:'VISUAL',command:'COMMAND',other:'KEYS'};
  // showmode prints the mode on the bottom row; a command line holds the cursor there.
  function vimMode(text,screen){
    const rows=(text||'').split('\n'),bottom=screen?.rows?rows[screen.rows-1]||'':rows.at(-1)||'';
    if(/^\s*-- (?:INSERT|REPLACE|VREPLACE)\b/.test(bottom))return 'insert';
    if(/^\s*-- (?:VISUAL|SELECT)\b/.test(bottom))return 'visual';
    if(screen?.cursor&&screen.cursor[1]===screen.rows-1&&/^[:/?]/.test(bottom))return 'command';
    return 'normal';
  }
  class ScreenKeys{
    constructor({bar,input,api,send,refresh,notice}){Object.assign(this,{bar,input,api,send,refresh,notice});this.pane='';this.mode=null;this.placeholder=null;}
    handles(target){return !this.bar.hidden&&this.vim&&target===this.pane;}
    update(pane,text,screen){
      // Other full-screen programs (Codex, editors with their own keys) get no generic bar.
      const vim=!!pane&&VIM.test(pane.command||'');
      if(!pane||!vim&&!(screen&&PAGER.test(pane.command||''))){if(!this.bar.hidden){this.bar.hidden=true;this.mode=null;}this.restorePlaceholder();return;}
      const mode=vim?vimMode(text,screen):'other';
      if(!this.bar.hidden&&mode===this.mode&&this.pane===pane.id&&this.vim===vim)return;
      Object.assign(this,{pane:pane.id,mode,vim});this.bar.hidden=false;this.render();
    }
    render(){
      const t=qLangScreenKeys.t,badge=node('span',LABELS[this.mode],'screen-mode');badge.dataset.mode=this.mode;
      // Keep the composer's own hint (phone or desktop wording) to restore when vim goes away.
      if(this.vim){this.placeholder??=this.input.placeholder;this.input.placeholder=t(this.mode==='insert'?'넣을 글 · 보내면 그대로 삽입':'vim 명령 · :w  /찾기  dd …');}else this.restorePlaceholder();
      const keys=node('div','','screen-key-list');
      for(const [label,data,title] of [...KEYS[this.mode],...(this.mode==='command'?[]:MOVES)]){
        const button=node('button',label,'quiet');button.type='button';button.title=t(title);button.setAttribute('aria-label',t(title));
        button.addEventListener('pointerdown',event=>event.preventDefault());button.addEventListener('click',()=>this.press(data));keys.append(button);
      }
      this.bar.replaceChildren(badge,keys);
    }
    restorePlaceholder(){if(this.placeholder!==null){this.input.placeholder=this.placeholder;this.placeholder=null;}}
    async press(data){
      const target=this.pane;
      try{await this.send({type:'raw',text:data},target);}catch(error){this.notice(error.message);}
      finally{if(target===this.pane)this.refresh();}
    }
    // Insert mode receives the draft verbatim; otherwise it is typed as keys and
    // a :, / or ? command line runs on send.
    async submit(text,target){
      const data=await this.api('/api/panes/'+encodeURIComponent(target)+'/snapshot?history=800');
      if(vimMode(data.text,data.screen)==='insert')return this.send({type:'text',text,submit:false},target);
      const line=/^[:/?]/.test(text)&&!/\n/.test(text.trim());
      return this.send({type:'raw',text:text.replace(/\r?\n/g,CR).replace(/\r$/,'')+(line?CR:'')},target);
    }
  }
  root.ScreenKeys=ScreenKeys;root.TmuxVimMode=vimMode;
})(globalThis);

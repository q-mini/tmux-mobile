/* Language-aware line coloring for the change tracker. Block comments and Python
   triple-quoted strings carry over to the next line through the returned state. */
(function(root){
 'use strict';
 const words=text=>new Set(text.split(' '));
 const C_TYPES='void int char short long float double signed unsigned bool size_t uint8_t uint16_t uint32_t uint64_t int8_t int16_t int32_t int64_t auto const static extern volatile register inline struct union enum typedef class template typename namespace virtual explicit mutable constexpr';
 const LANGS={
  python:{line:'#',strings:['"""',"'''",'"',"'"],prefix:/[rRbBfFuU]{1,2}$/,decorator:true,defines:/^(?:def|class)$/,
   keywords:words('def class return if elif else for while in is not and or import from as with try except finally raise pass break continue lambda async await yield global nonlocal del assert match case'),
   constants:words('None True False self cls'),
   builtins:words('print len range open int float str list dict set tuple bool type isinstance super enumerate zip map filter sorted min max sum abs any all repr format iter next getattr setattr hasattr Exception ValueError TypeError KeyError RuntimeError')},
  tcl:{tclComment:true,strings:['"'],variables:/^\$(?:\{[^}]*\}|(?:::)?[A-Za-z_]\w*(?:::\w+)*(?:\([^)]*\))?)/,options:true,defines:/^proc$/,
   keywords:words('proc set if elseif else then for foreach while return break continue switch default catch error try finally throw global upvar uplevel variable namespace eval expr incr source package list lappend lindex llength lrange lsearch lsort lreplace linsert concat join split string regexp regsub format scan dict array info file glob open close gets puts read exec exit unset append after update'),
   constants:words('true false')},
  c:{line:'//',block:['/*','*/'],strings:['"',"'"],preprocessor:true,
   keywords:words('if else for while do switch case default break continue return goto sizeof new delete this throw try catch using public private protected friend operator nullptr NULL true false '+C_TYPES)},
  shell:{line:'#',strings:['"',"'"],variables:/^\$(?:\{[^}]*\}|[A-Za-z_]\w*|[0-9@#?*$!-])/,options:true,
   keywords:words('if then else elif fi for while until do done case esac in function return exit break continue local export readonly source alias unset set shift trap eval exec cd echo printf test')},
  verilog:{line:'//',block:['/*','*/'],strings:['"'],backtick:true,
   keywords:words('module endmodule input output inout wire reg logic integer real parameter localparam assign always always_ff always_comb always_latch initial begin end if else case casez casex endcase default for while repeat forever posedge negedge or and not generate endgenerate genvar function endfunction task endtask signed unsigned typedef struct enum package endpackage import interface endinterface modport'),
   constants:words('')},
  javascript:{line:'//',block:['/*','*/'],strings:['"',"'",'`'],
   keywords:words('function return if else for while do switch case default break continue const let var new delete typeof instanceof in of class extends super this throw try catch finally async await yield import export from as static get set void'),
   constants:words('null undefined true false NaN Infinity')}
 };
 const EXTENSIONS={py:'python',pyw:'python',tcl:'tcl',sdc:'tcl',xdc:'tcl',upf:'tcl',tk:'tcl',c:'c',h:'c',cc:'c',cpp:'c',cxx:'c',hpp:'c',hh:'c',hxx:'c',cu:'c',
  sh:'shell',bash:'shell',zsh:'shell',csh:'shell',tcsh:'shell',ksh:'shell',v:'verilog',vh:'verilog',sv:'verilog',svh:'verilog',js:'javascript',cjs:'javascript',mjs:'javascript',ts:'javascript'};
 function language(path,firstLine=''){
  const name=path.split('/').pop().toLowerCase(),dot=name.lastIndexOf('.'),extension=dot>=0?name.slice(dot+1):'';
  if(EXTENSIONS[extension])return EXTENSIONS[extension];
  if(/^(?:\.?bashrc|\.?profile|\.?zshrc|\.?cshrc)$/.test(name))return'shell';
  const shebang=/^#!.*\b(python[\d.]*|tclsh|wish|bash|sh|zsh|csh|tcsh|node)\b/.exec(firstLine);
  return shebang?{tclsh:'tcl',wish:'tcl',node:'javascript'}[shebang[1]]||(shebang[1].startsWith('python')?'python':'shell'):'';
 }
 // Returns {tokens:[{text,kind}], state}; kind '' is plain text.
 function line(lang,text,state=null){
  const spec=LANGS[lang],tokens=[];
  const push=(value,kind='')=>{if(!value)return;const last=tokens[tokens.length-1];if(last&&last.kind===kind)last.text+=value;else tokens.push({text:value,kind});};
  if(!spec){push(text);return{tokens,state:null};}
  let index=0,commandStart=true,defining=false;
  const close=(end,kind)=>{const at=text.indexOf(end,index);if(at<0){push(text.slice(index),kind);index=text.length;return false;}push(text.slice(index,at+end.length),kind);index=at+end.length;return true;};
  if(state?.block){if(close(state.block,'comment'))state=null;else return{tokens,state};}
  else if(state?.string){if(close(state.string,'string'))state=null;else return{tokens,state};}
  if(spec.preprocessor&&/^\s*#/.test(text)){
   const match=/^(\s*#\s*\w*)(.*)$/.exec(text);push(match[1],'preprocessor');index=match[1].length;
   const include=/^(\s*)(<[^>]*>)/.exec(match[2]);if(include){push(include[1]);push(include[2],'string');index+=include[0].length;}
  }
  while(index<text.length){
   const rest=text.slice(index),ch=text[index];
   if(/\s/.test(ch)){const space=/^\s+/.exec(rest)[0];push(space);index+=space.length;continue;}
   if(spec.line&&rest.startsWith(spec.line)&&(lang!=='shell'||index===0||/[\s;|&(]/.test(text[index-1]))){push(rest,'comment');break;}
   if(spec.tclComment&&ch==='#'&&commandStart){push(rest,'comment');break;}
   if(spec.block&&rest.startsWith(spec.block[0])){
    const end=text.indexOf(spec.block[1],index+spec.block[0].length);
    if(end<0){push(rest,'comment');return{tokens,state:{block:spec.block[1]}};}
    push(text.slice(index,end+spec.block[1].length),'comment');index=end+spec.block[1].length;continue;
   }
   const quote=spec.strings.find(mark=>rest.startsWith(mark));
   if(quote){
    let at=index+quote.length;
    const escapes=!(lang==='shell'&&quote==="'");
    while(at<text.length&&!text.startsWith(quote,at))at+=escapes&&text[at]==='\\'?2:1;
    if(at>=text.length){push(rest,'string');return{tokens,state:quote.length===3?{string:quote}:state};}
    push(text.slice(index,at+quote.length),'string');index=at+quote.length;commandStart=false;continue;
   }
   if(spec.variables&&ch==='$'){const variable=spec.variables.exec(rest);if(variable){push(variable[0],'variable');index+=variable[0].length;commandStart=false;continue;}}
   if(spec.decorator&&ch==='@'&&/^@[\w.]+/.test(rest)&&!text.slice(0,index).trim()){const name=/^@[\w.]+/.exec(rest)[0];push(name,'decorator');index+=name.length;continue;}
   if(spec.backtick&&ch==='`'){const name=/^`\w*/.exec(rest)[0];push(name,'preprocessor');index+=name.length;continue;}
   if(spec.backtick&&ch==='$'&&/^\$\w+/.test(rest)){const name=/^\$\w+/.exec(rest)[0];push(name,'builtin');index+=name.length;continue;}
   const number=/^(?:\d*'[sS]?[bBoOdDhH][\da-fA-F_xXzZ?]+|0[xX][\da-fA-F_]+|0[bB][01_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?[uUlLfFjJ]*)/.exec(rest);
   if(number&&(index===0||!/[\w.]/.test(text[index-1]))){push(number[0],'number');index+=number[0].length;commandStart=false;continue;}
   if(spec.options&&ch==='-'&&(index===0||/\s/.test(text[index-1]))&&/^-{1,2}[A-Za-z][\w-]*/.test(rest)){const option=/^-{1,2}[A-Za-z][\w-]*/.exec(rest)[0];push(option,'option');index+=option.length;commandStart=false;continue;}
   const word=/^[A-Za-z_][\w]*(?:::\w+)*/.exec(rest);
   if(word){
    const value=word[0],after=text.slice(index+value.length);
    const kind=defining?'function':spec.keywords.has(value)?'keyword':spec.constants?.has(value)?'constant':spec.builtins?.has(value)?'builtin':/^\s*\(/.test(after)&&lang!=='tcl'&&lang!=='shell'?'function':lang==='tcl'&&commandStart?'function':'';
    push(value,kind);defining=!!spec.defines?.test(value);index+=value.length;commandStart=false;continue;
   }
   push(ch);index++;
   commandStart=lang==='tcl'&&/[;\[]/.test(ch);
  }
  return{tokens,state};
 }
 root.QSyntax={language,line};
})(globalThis);

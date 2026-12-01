"""Recognize a currently visible terminal choice dialog, never saved chat text."""
import re

ESCAPE = re.compile(r'\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[()][0-2A-Z]|[@-_])')
CHECKBOX = r'(?:\[[ xX✔✓]\]|[☐☑☒◻◼□■✔✓])'
OPTION = re.compile(r'^\s*[↑↓]?\s*(?P<active>[❯›>])?\s*(?P<check>' + CHECKBOX + r')?\s*(?P<number>\d{1,2})[.)]\s+(?P<label>\S.*)$')
RULE = re.compile(r'^\s*[-─━═_–—=]{3,}\s*$')
# Claude's fullscreen dialogs open under an upper-block edge that may carry a label.
BORDER = re.compile(r'^\s*▔{3,}')
MENU_FOOTER = re.compile(r'^\s*enter\s+(?:to\s+)?(?:select|default)\s*[·•|]\s*(?:s\s+session\s*[·•|]\s*)?esc\s+(?:to\s+)?back\s*$', re.I)
CONFIRM_TITLE = re.compile(r'^\s*(?:.*?[.!]\s+)?(?:Do you want to .+|Would you like to .+)\?\s*$', re.I)
CONFIRM_START = re.compile(r'^\s*(?:Do you want to\b|Would you like to\b)|\b(?:Do you want|Would you like) to proceed\?\s*$', re.I)
CONFIRM_OPTION = re.compile(r'^\s*(?P<active>[❯›>])?\s*(?:(?P<number>\d{1,2})[.)]\s+)?(?P<label>(?:Yes|No)\b.*)$', re.I)
CONFIRM_HINT = re.compile(r'^\s*(?:(?:press\s+)?(?:enter|esc(?:ape)?|tab|shift\+tab|ctrl\+[a-z]|↑|↓|←|→|arrow keys)\b.*|[·•|]\s*.*)$', re.I)
OSC8_LINK = re.compile(r'\x1b\]8;[^;\x07\x1b]*;(https://[^\x07\x1b\s]+)(?:\x07|\x1b\\)')
AUTH_URL = re.compile(r'https://(?:claude\.ai|claude\.com|console\.anthropic\.com|platform\.claude\.com|auth\.openai\.com|chatgpt\.com)/[^\s<>"\']+')


def native_model_picker(lines, positions=False):
    """Claude's compact model menu and horizontal effort picker."""
    at=next((i for i in range(len(lines)-1,-1,-1) if lines[i].strip() in {'Select model','Effort'}),None)
    if at is None:return None
    before=next((row for row in reversed(lines[:at]) if row.strip()),'')
    # Newer Claude Code draws the picker's top edge with upper-block characters.
    if before and not RULE.fullmatch(before) and not BORDER.match(before):return None
    # A fenced transcript is display data, never an actionable terminal menu.
    fences=0
    for row in lines[:at]:
        if re.match(r'^\s*(?:[•●⏺]\s+)?(?:`{3,}|~{3,})',row):fences+=1
    if fences%2:return None
    horizontal=lines[at].strip()=='Effort'
    footer_at=next((i for i in range(at+1,len(lines)) if re.search(r'Enter to (?:save|set as default|confirm)',lines[i],re.I) and re.search(r'Esc to cancel',lines[i],re.I)),None)
    if horizontal and footer_at is None:return None
    end=footer_at if footer_at is not None else len(lines)
    if footer_at is not None:
        tail=[row.strip() for row in lines[footer_at+1:] if row.strip() and not RULE.fullmatch(row)]
        if any(not re.match(r'^(?:[›❯>]\s*$|\w+@[\w.-]+:|(?:Opus|Sonnet|Haiku|Fable)\b|[⏵▸»])',row) for row in tail):return None
    footer=lines[footer_at].strip() if footer_at is not None else ''
    options=[];selected=None;effort=None;toggle=None
    if horizontal:
        levels_at=next((i for i in range(at+1,end) if re.search(r'\blow\s+medium\s+high\s+xhigh\s+max\b',lines[i],re.I)),None)
        if levels_at is None:return None
        levels=list(re.finditer(r'\b(low|medium|high|xhigh|max)\b',lines[levels_at],re.I))
        marker=next((re.search(r'[▲▴△^]',lines[i]) for i in range(levels_at-1,max(at,levels_at-3),-1) if re.search(r'[▲▴△^]',lines[i])),None)
        if marker is None:return None
        selected=min(range(len(levels)),key=lambda i:abs((levels[i].start()+levels[i].end()-1)/2-marker.start()))
        for i,match in enumerate(levels):
            option={'number':i+1,'label':match[1].lower(),'description':'','checked':False,'checkbox':False}
            if positions:option.update(row=levels_at,row_end=levels_at+1,col=match.start(),col_end=match.end())
            options.append(option)
        effort={'level':options[selected]['label'],'note':'default' if any('default effort' in row.lower() for row in lines[at:end]) else '', 'adjustable':True}
        ultra=next((re.search(r'Ultracode\s+(on|off)\b',row,re.I) for row in lines[at:end] if re.search(r'Ultracode\s+(on|off)\b',row,re.I)),None)
        if ultra:toggle={'label':'Ultracode','value':ultra[1].lower()=='on','key':'tab'}
    else:
        if not any('Your pick is the default for new sessions.' in row for row in lines[at+1:min(at+4,end)]):return None
        effort_row=next((i for i in range(at+1,end) if re.search(r'\b(?:Low|Medium|High|xHigh|Max|Ultra) effort.*[←↔]',lines[i],re.I)),None)
        if effort_row is None:return None
        if footer_at is None:
            tail=[row.strip() for row in lines[effort_row+1:] if row.strip() and not RULE.fullmatch(row)]
            if any(not re.match(r'^(?:[›❯>]\s*$|\w+@[\w.-]+:|(?:Opus|Sonnet|Haiku|Fable)\b|[⏵▸»])',row) for row in tail):return None
            end=effort_row+1
        for rowno in range(at+1,effort_row):
            row=lines[rowno];match=OPTION.match(row)
            more=re.fullmatch(r'\s*([❯›>])?\s*[▸▹▶►]\s+More models\s*',row)
            if not match and not more:continue
            number=int(match['number']) if match else len(options)+1
            if number!=len(options)+1:return None
            label=match['label'] if match else 'More models'
            parts=re.split(r'\s{2,}',label,maxsplit=1)
            if (match and match['active']) or (more and more[1]):
                if selected is not None:return None
                selected=len(options)
            option={'number':number,'label':parts[0],'description':parts[1] if len(parts)>1 else '', 'checked':False,'checkbox':False}
            if positions:option.update(row=rowno,row_end=rowno+1)
            options.append(option)
        match=re.search(r'\b(Low|Medium|High|xHigh|Max|Ultra) effort(?:\s+\(([^)]+)\))?',lines[effort_row],re.I)
        effort={'level':match[1],'note':match[2] or '', 'adjustable':True}
        if len(options)<2 or selected is None:return None
    return {'kind':'single','purpose':'model','title':'Effort' if horizontal else 'Select model','options':options,'selected':selected,'tabs':'','progress':'','text':'\n'.join(lines[at:end]).strip(),'footer':footer,'effort':effort,'select_key':'s' if re.search(r'\bs (?:to use|for) this session only',footer) else 'Enter',**({'navigation_axis':'horizontal'} if horizontal else {}),**({'toggle':toggle} if toggle else {})}


def confirmation(lines, positions=False, raw=None):
    """Claude and Codex permission prompts can end at No (esc), without an Enter footer."""
    at, title_end, title = None, None, ''
    for first in range(len(lines)-1, -1, -1):
        if not CONFIRM_START.search(lines[first]):
            continue
        parts = []
        for last in range(first, min(first+20, len(lines))):
            row = lines[last]
            if not row.strip() or RULE.fullmatch(row) or CONFIRM_OPTION.fullmatch(row):
                break
            parts.append(row.strip())
            joined = ' '.join(parts)
            if CONFIRM_TITLE.fullmatch(joined):
                at, title_end, title = first, last+1, joined
                break
        if at is not None:
            break
    if at is None:
        return None
    options, selected, hint_at, details = [], None, None, []
    for row in range(title_end, len(lines)):
        text = lines[row]
        if not text.strip():
            continue
        if CONFIRM_HINT.fullmatch(text):
            if not options:
                return None
            hint_at = row if hint_at is None else hint_at
            continue
        if hint_at is not None:
            return None  # A prompt, reply or status after an old dialog is not live.
        # Later choices such as "Tell Claude what to change" continue the numbering.
        match = CONFIRM_OPTION.fullmatch(text) or (re.fullmatch(r'^\s*(?P<active>[❯›>])?\s*(?P<number>\d{1,2})[.)]\s+(?P<label>\S.*)$', text) if options else None)
        if match:
            number = int(match['number']) if match['number'] else len(options)+1
            if number != len(options)+1:
                return None
            if match['active']:
                if selected is not None:
                    return None
                selected = len(options)
            options.append({'number': number,'label': match['label'],'description': '', 'checked': False,'checkbox': False})
            hotkey = re.search(r'\((?P<key>[a-z]|esc)\)\s*$', match['label'])
            if hotkey:
                options[-1]['hotkey'] = hotkey['key']
            if positions:
                options[-1].update(row=row,row_end=row+1)
        elif options and re.match(r'^\s{2,}\S', text) and not re.match(r'^\s*(?:[❯›>]|[⏵✻✽✳✶✢✦]|(?:Opus|Sonnet|Haiku|GPT|Claude Code)\b|\w+@\w+)', text, re.I) and not RULE.fullmatch(text):
            options[-1]['description'] = (options[-1]['description']+' '+text.strip()).strip()[:2000]
            if positions:
                options[-1]['row_end']=row+1
        elif not options and row - title_end < 20 and not RULE.fullmatch(text):
            # Codex prints the environment, reason and command between its question and choices.
            details.append(row)
        else:
            return None
    if not 2 <= len(options) <= 10 or selected is None or not options[0]['label'].lower().startswith('yes'):
        return None
    plan = bool(re.search(r'\bplan\b.*\bproceed\?$', title, re.I))
    if not plan and not any(item['label'].lower().startswith('no') for item in options):
        return None
    start = next((i+1 for i in range(at-1,-1,-1) if RULE.fullmatch(lines[i])),at)
    if start == at:
        start = next((i for i in range(at-1,max(-1,at-60),-1) if re.fullmatch(r'\s*(?:Bash command|(?:Read|Edit|Write|Create) file|Tool use|Permission request)\s*',lines[i],re.I)),at)
    if details:
        start = at
    # Only the current native request is actionable; quoted/fenced examples are not.
    fence = None
    for row in lines[:at]:
        match = re.match(r'^\s*(?:[•●⏺]\s+)?(`{3,}|~{3,})(.*)$',row)
        if match:
            if fence is None:
                fence = match[1]
            elif not match[2].strip() and match[1][0] == fence[0] and len(match[1]) >= len(fence):
                fence = None
    if fence is not None:
        return None
    first, last = (details[0], details[-1]+1) if details else (start, at)
    context='\n'.join(lines[first:last]).strip()[-6000:]
    footer = '\n'.join(lines[hint_at:]).strip()[:1000] if hint_at is not None else ''
    custom = next((item['number'] for item in options if re.fullmatch(r'Tell Claude what to change', item['label'], re.I)), None)
    return {'kind':'single','purpose':'permission','title':title, 'context':context,
            'options':options,'selected':selected,'tabs':'','progress':'',
            'text':'\n'.join(lines[start:hint_at]).strip()[:10000],
            'footer':footer,
            # Keep diff and command colors for the reader; tmux restates SGR per cell run.
            **({'context_ansi': '\n'.join(raw[first:last]).strip()[-12000:]} if raw and context else {}),
            **({'permission_kind': 'plan'} if plan else {}),
            # A narrow Codex pane folds the command into "[… 8 lines] ^a view all".
            **({'keys': [{'key': 'C-a', 'label': 'view all'}]} if re.search(r'\^a view all', context) else {}),
            **({'custom_choice': custom} if custom is not None else {}),
            **({'amend': True} if re.search(r'\bTab to amend\b', footer, re.I) else {})}


def workspace_trust(lines, positions=False):
    """Claude's startup trust chooser is unnumbered and puts No before Yes."""
    if not lines or not re.fullmatch(r'\s*Enter to confirm\s*[·•|]\s*Esc to cancel\s*', lines[-1], re.I):
        return None
    start = next((i for i in range(len(lines)-1, -1, -1) if lines[i].strip() == 'Accessing workspace:'), None)
    if start is None:
        return None
    # Do not turn a code sample or old quoted startup screen into live buttons.
    fence = None
    for row in lines[:start]:
        match = re.match(r'^\s*(?:[•●⏺]\s+)?(`{3,}|~{3,})(.*)$', row)
        if match:
            if fence is None:
                fence = match[1]
            elif not match[2].strip() and match[1][0] == fence[0] and len(match[1]) >= len(fence):
                fence = None
    if fence is not None:
        return None
    matches = []
    for row in range(start+1, len(lines)-1):
        match = re.fullmatch(r'\s*(?P<active>[❯›>])?\s*(?P<label>No, exit|Yes, I trust this folder)\s*', lines[row])
        if match:
            matches.append((row, match))
    if [match['label'] for _, match in matches] != ['No, exit', 'Yes, I trust this folder'] or sum(bool(match['active']) for _, match in matches) != 1:
        return None
    if any(line.strip() for line in lines[matches[-1][0]+1:-1]):
        return None
    context = '\n'.join(lines[start+1:matches[0][0]]).strip()
    if 'Claude Code' not in context or not re.search(r'^\s*(?:/|[A-Za-z]:[\\/])\S*', context, re.M):
        return None
    options = []
    for number, (row, match) in enumerate(matches, 1):
        item = {'number': number, 'label': match['label'], 'description': '', 'checked': False, 'checkbox': False}
        if positions:
            item.update(row=row, row_end=row+1)
        options.append(item)
    return {'kind': 'single', 'purpose': 'permission', 'permission_kind': 'workspace',
            'title': '이 폴더를 신뢰할까요?', 'context': context, 'options': options,
            'selected': next(i for i, (_, match) in enumerate(matches) if match['active']),
            'tabs': '', 'progress': '', 'text': '\n'.join(lines[start:-1]).strip()[:10000], 'footer': lines[-1].strip()}


def styled(raw):
    """Per-character flags (1 bold, 2 dim, 4 reverse); tmux carries SGR state across rows."""
    state, result = 0, []
    for line in raw:
        flags, at = [], 0
        for match in ESCAPE.finditer(line):
            flags.extend([state] * (match.start() - at))
            at = match.end()
            if not (match[0].startswith('\x1b[') and match[0].endswith('m')):
                continue
            groups, index = (match[0][2:-1] or '0').split(';'), 0
            while index < len(groups):
                head = groups[index].split(':')[0]
                value = int(head) if head.isdigit() else 0 if not head else -1
                if value == 0:
                    state = 0
                elif value in (1, 2, 7):
                    state |= {1: 1, 2: 2, 7: 4}[value]
                elif value == 22:
                    state &= ~3
                elif value == 27:
                    state &= ~4
                elif value in (38, 48, 58) and ':' not in groups[index]:
                    # 38;5;n and 38;2;r;g;b carry their colour as further fields.
                    mode = groups[index+1] if index + 1 < len(groups) else ''
                    index += 2 if mode == '5' else 4 if mode == '2' else 0
                index += 1
        flags.extend([state] * (len(line) - at))
        result.append(flags)
    return result


HINT_KEY = r'(?:shift\+tab|ctrl[+-][a-z]|\^[a-z]|enter|return|esc(?:ape)?|tab|space|backspace|pgup|pgdn|page ?up|page ?down|home|end|type|↑/↓|←/→|↑↓|←→|[↑↓←→]|[a-z0-9?/])'
HINT_SEGMENT = re.compile(r'(?:(?:press|hit)\s+)?(?P<keys>' + HINT_KEY + r'(?:\s*(?:/|,|or)\s*' + HINT_KEY + r')*)(?:\s*·\s*|\s+)(?:(?:to|for)\s+)?(?P<action>[a-z][^·•|]{0,70}?)[.…]*', re.I)
DIALOG_VERBS = set('select confirm cancel continue close back exit navigate toggle submit save view add adjust switch resume open dismiss quit move change complete amend approve deny preview expand scroll clear default session set use go browse focus retry edit search filter pick choose delete rename copy accept reject apply enable disable keep restore run send show hide install create new help connect verify restart refresh'.split())
STATUS_VERBS = {'shortcuts', 'agents', 'interrupt', 'newline', 'newlines', 'cycle', 'background', 'queue'}


def hints(line):
    """Parse a footer such as 'Enter to select · Esc to cancel'; prose returns None."""
    text = line.strip()
    if not text or len(text) > 400:
        return None
    # "Press Enter to retry. (Esc to continue without logging in)" carries a second hint in parentheses.
    text = re.sub(r'\.?\s*\(((?:press\s+)?(?:esc|enter|tab|space)\s+to\s[^)]*)\)', r' · \1', text, flags=re.I)
    chunks = []
    for part in re.split(r'\s{2,}', text):
        # Codex presets write "n · new"; elsewhere a middle dot separates hints.
        chunks.extend([part] if re.fullmatch(HINT_KEY + r'\s*·\s*[a-z].*', part, re.I) else re.split(r'\s*[·•|]\s*', part))
    segments = []
    for chunk in chunks:
        segments.extend(re.split(r',?\s+or\s+(?=(?:press\s+)?' + HINT_KEY + r'\s+(?:to|for)\b)', chunk, flags=re.I))
    segments = [segment.strip() for segment in segments if segment.strip()]
    parsed = [(match['keys'], match['action'].strip()) for segment in segments if (match := HINT_SEGMENT.fullmatch(segment))]
    verbs = [re.sub(r'\W', '', action.split()[0].lower()) for _, action in parsed]
    if not parsed or len(parsed) < .7 * len(segments) or not any(verb in DIALOG_VERBS for verb in verbs) or all(verb in STATUS_VERBS for verb in verbs):
        return None
    return parsed


def hint_keys(parsed):
    """Buttons for the keys a dialog advertises, in the dialog's own order."""
    names = {'enter': 'enter', 'return': 'enter', 'esc': 'escape', 'escape': 'escape', 'tab': 'tab', 'shift+tab': 'btab',
             'space': 'space', 'backspace': 'backspace', 'pgup': 'pageup', 'page up': 'pageup', 'pageup': 'pageup',
             'pgdn': 'pagedown', 'page down': 'pagedown', 'pagedown': 'pagedown', 'home': 'home', 'end': 'end',
             '↑': 'up', '↓': 'down', '←': 'left', '→': 'right'}
    result, seen = [], set()
    for keys, action in parsed:
        for token in re.split(r'\s*(?:/(?=\S)|,|\bor\b)\s*', keys.strip()):
            token = token.strip()
            lower = token.lower()
            if lower == 'type' or not token:
                continue
            found = [names[c] for c in token if c in '↑↓←→'] if re.fullmatch(r'[↑↓←→]+', token) else [names.get(lower) or (
                'C-' + lower[-1] if re.fullmatch(r'(?:ctrl[+-]|\^)[a-z]', lower) else token if re.fullmatch(r'[A-Za-z0-9?/]', token) else None)]
            for key in found:
                if key and key not in seen:
                    seen.add(key)
                    result.append({'key': key, 'label': action[:80]})
    return result


def bottom_hints(lines):
    """The key-hint rows that end a live dialog: (first row, last row, parsed hints)."""
    last = len(lines) - 1
    parsed = hints(lines[last]) if last >= 0 else None
    # Codex prints a short notice such as "Login timed out" under its sign-in hints; spinners
    # ("✻ Working…") and prompts below hints mean the dialog has already closed.
    if not parsed and last > 0 and len(lines[last].strip()) <= 60 and re.fullmatch(r'\s*[A-Za-z][\w ,.\'-]*[\w.!]', lines[last]) and not re.search(r'working|thinking|interrupt', lines[last], re.I):
        last -= 1
        while last > 0 and not lines[last].strip() and len(lines) - last < 4:
            last -= 1
        parsed = hints(lines[last])
    if not parsed:
        return None
    first = last
    while first > 0 and last - first < 2 and (more := hints(lines[first-1])):
        parsed, first = more + parsed, first - 1
    return first, last, parsed


def wrapped_urls(rows):
    """Visible sign-in links; a long URL continues on rows without spaces."""
    urls = []
    for index, row in enumerate(rows):
        match = AUTH_URL.search(row)
        if not match:
            continue
        value = match[0]
        for more in rows[index+1:]:
            part = more.strip()
            if len(row.rstrip()) < 60 or not re.fullmatch(r'[A-Za-z0-9%_~:/?#@!$&()*+,;=.-]+', part):
                break
            value, row = value + part, more
        if value not in urls:
            urls.append(value)
    return urls


def login_frame(lines, links):
    """Claude's browser-code sign in and Codex's browser or device-code screens."""
    tail = len(lines) - 1
    paste = next((i for i in range(tail, max(-1, tail-3), -1) if re.match(r'^\s*Paste (?:the )?(?:authorization )?code here(?: if prompted)?\s*>', lines[i], re.I)), None)
    if paste is not None:
        anchor = next((i for i in range(paste, max(-1, paste-30), -1) if re.search(r"Browser didn.t open|Use the url below", lines[i], re.I)), None)
        if anchor is None:
            return None
        urls = [url for url in links if AUTH_URL.fullmatch(url)] or wrapped_urls(lines[anchor:paste])
        value = lines[paste].split('>', 1)[1].strip()
        return {'kind': 'panel', 'purpose': 'login', 'agent': 'Claude', 'title': lines[anchor].strip(), 'options': [], 'selected': None,
                'tabs': '', 'progress': '', 'text': '\n'.join(lines[anchor:]).strip()[:4000], 'footer': '', 'links': urls[:3],
                'input': {'secret': True, 'submit': True}, 'input_empty': not value, 'keys': [{'key': 'escape', 'label': 'cancel'}], 'notify': False}
    if not re.fullmatch(r'\s*Press esc to cancel\s*', lines[tail] if lines else '', re.I):
        return None
    anchor = next((i for i in range(tail, max(-1, tail-30), -1) if re.search(r'Finish signing in via your browser', lines[i], re.I)), None)
    if anchor is None:
        return None
    block = lines[anchor:tail]
    codes = [match[1] for row in block if (match := re.fullmatch(r'\s*([A-Z0-9]{4,5}-[A-Z0-9]{4,6})\s*', row))]
    return {'kind': 'panel', 'purpose': 'login', 'agent': 'Codex', 'title': lines[anchor].strip(), 'options': [], 'selected': None,
            'tabs': '', 'progress': '', 'text': '\n'.join(block).strip()[:4000], 'footer': lines[tail].strip(), 'links': wrapped_urls(block)[:3],
            'codes': codes[:2], 'keys': [{'key': 'escape', 'label': 'cancel'}], 'notify': False}


VIM_CHOICE = re.compile(r'\s*(?P<pre>[^\[\](),:]*?)(?:\[(?P<default>[A-Za-z])\]|\((?P<key>[A-Za-z])\))(?P<post>[^\[\](),:]*?)\s*')


def terminal_prompt(lines, cursor_line=None, positions=False):
    """vim/ex prompts answered by one key: swap file, confirm, :s///c, hit-enter and more."""
    at = len(lines) - 1
    if at < 0 or cursor_line is not None and cursor_line != at:
        return None
    text = lines[at].strip()
    base = {'tabs': '', 'progress': '', 'footer': text, 'notify': False, 'purpose': 'prompt'}
    title_at = next((i for i in range(at-1, max(-1, at-4), -1) if lines[i].strip()), None)
    options = []
    if re.fullmatch(r'replace with .* \(y/n/a/q/l/\^E/\^Y\)\?', text):
        for number, (key, label) in enumerate([('y', 'Yes, replace'), ('n', 'No, skip'), ('a', 'All'), ('q', 'Quit'), ('l', 'Replace this one and stop')], 1):
            options.append({'number': number, 'label': label, 'description': '', 'checked': False, 'checkbox': False, 'hotkey': key})
        return {**base, 'kind': 'single', 'title': text, 'context': '', 'options': options, 'selected': 0, 'hotkeys': True, 'text': text}
    items = text[:-1].split(',') if text.endswith(':') else []
    if 2 <= len(items) <= 8 and all(VIM_CHOICE.fullmatch(item) for item in items):
        column = lines[at].index(text)
        for number, item in enumerate(items, 1):
            match = VIM_CHOICE.fullmatch(item)
            key = match['default'] or match['key']
            options.append({'number': number, 'label': (match['pre'] + key + match['post']).strip(), 'description': '', 'checked': False,
                            'checkbox': False, 'hotkey': key.lower(), **({'default': True} if match['default'] else {})})
            if positions:
                options[-1].update(row=at, row_end=at+1, col=column, col_end=column+len(item))
            column += len(item) + 1
        start = next((i for i in range(at-1, max(-1, at-40), -1) if re.match(r'^E\d+: ', lines[i])), title_at)
        context = '\n'.join(lines[start:title_at]).strip() if start is not None and title_at is not None else ''
        return {**base, 'kind': 'single', 'title': lines[title_at].strip() if title_at is not None else text, 'context': context[-6000:],
                'options': options, 'selected': next((i for i, item in enumerate(options) if item.get('default')), 0), 'hotkeys': True,
                'text': '\n'.join(lines[start if start is not None else at:]).strip()[:10000]}
    pager = re.fullmatch(r'-- More --(?:\s+SPACE/d/j.*)?', text)
    if re.fullmatch(r'(?:Press|Hit) ENTER or type command to continue', text) or pager:
        start = next((i+1 for i in range(at-1, max(-1, at-30), -1) if re.fullmatch(r'~\s*', lines[i])), max(0, at-30))
        keys = [{'key': 'space', 'label': 'next page'}, {'key': 'b', 'label': 'previous page'}, {'key': 'enter', 'label': 'next line'},
                {'key': 'q', 'label': 'quit'}] if pager else [{'key': 'enter', 'label': 'continue'}]
        return {**base, 'kind': 'panel', 'title': text, 'text': '\n'.join(lines[start:at]).strip()[-6000:], 'options': [], 'selected': None, 'keys': keys}
    if re.fullmatch(r'Type number and <Enter>(?: or click with the mouse)? \(q or empty cancels\):', text):
        start = next((i+1 for i in range(at-1, max(-1, at-40), -1) if re.fullmatch(r'~\s*', lines[i])), max(0, at-40))
        return {**base, 'kind': 'panel', 'title': text, 'text': '\n'.join(lines[start:at]).strip()[-6000:], 'options': [], 'selected': None,
                'keys': [{'key': 'q', 'label': 'cancel'}], 'input': {'secret': False, 'submit': True}}
    return None


CURSOR_ROW = re.compile(r'^(?P<gutter>\s*)(?P<mark>[❯›>▶►])\s+(?P<text>\S.*)$')
OVERFLOW = re.compile(r'^\s*(?:[↑↓]\s*(?:\d+\s+more\b.*|more\s+(?:above|below)\b.*)?|(?:…|\.\.\.)\s*\+\d+\s+\w+.*)\s*$')
LIST_MARK = re.compile(r'^(?:\[(?P<tick>[ xX✔✓])\]|(?P<mark>[☐☑☒◻◼□■◯◉●○✔✓]))\s+')


def dialog_top(lines, before):
    """Claude's dialog edge above row `before` (Codex pickers have none); edges may carry a label."""
    return next((i+1 for i in range(before-1, max(-1, before-80), -1)
                 if BORDER.match(lines[i]) or re.match(r'^\s*[─━]{8,}', lines[i]) and lines[i].count('─') + lines[i].count('━') >= max(40, .8 * len(lines[i].strip()))), None)


def heading(lines, end, top):
    """(first row, text) naming a dialog: rows under Claude's edge, or Codex's nearest blocks."""
    if top is None:
        top, gap, i, count = end, 0, end - 1, 0
        # Codex separates its title from earlier output by two blank rows.
        while i >= 0 and count < 6:
            if not lines[i].strip():
                if count and gap:
                    break
                gap = gap + 1 if count else 0
            else:
                gap, count, top = 0, count + 1, i
            i -= 1
    rows = [re.sub(r'^\s*[│┃]\s?|\s?[│┃]\s*$', '', row).strip() for row in lines[top:end]
            if row.strip() and not re.fullmatch(r'\s*[╭╰][─━]+[╮╯]?\s*', row)]
    return top, '\n'.join(row for row in rows if row).strip()[:3000]


def cursor_list(lines, styles, hint_at, parsed, positions=False, edge=True):
    """Any live picker with one ❯/› cursor row: numbered, unnumbered, checkboxes or sections."""
    top = dialog_top(lines, hint_at)
    low = top if top is not None else max(0, hint_at - 60)
    at = next((i for i in range(hint_at-1, low-1, -1) if CURSOR_ROW.match(lines[i])), None)
    if at is None:
        return None
    # Claude opens every dialog under an edge; Codex (› or >) separates them with blank rows.
    if edge and top is None and CURSOR_ROW.match(lines[at])['mark'] == '❯':
        return None
    col = CURSOR_ROW.match(lines[at]).start('text')
    number_prefix = re.compile(r'(?:' + CHECKBOX + r'\s*)?\d{1,2}[.)]\s+(?=\S)')
    numbered = number_prefix.match(lines[at][col:])
    # Only the current entry may carry ✔, so unmarked rows start after the mark.
    current_mark = None if numbered else LIST_MARK.match(lines[at][col:])
    columns = {col, col + current_mark.end()} if current_mark else {col}
    if top is not None and sum(bool(CURSOR_ROW.match(row)) for row in lines[top:hint_at]) > 1:
        return None  # Two focus marks: which one Enter acts on is unknowable.

    def kind(i):
        text = lines[i]
        if not text.strip():
            return 'blank'
        lead = re.match(r'^\s*(?:([❯›>▶►↑↓])\s+)?', text)
        if lead[1] and lead[1] in '❯›>▶►' and i != at:
            return 'cursor'
        start = lead.end()
        if start in columns:
            prefix = number_prefix.match(text[start:]) if numbered else LIST_MARK.match(text[start:])
            if numbered and not prefix:
                return 'desc'
            # Claude dims a choice's number but never its label; descriptions are dim throughout.
            first = start + (prefix.end() if prefix else 0)
            flag = styles[i][first] if styles and first < len(styles[i]) else 0
            if i != at and flag & 2:
                return 'desc'
            if i != at and flag & 1 and not flag & 4:
                return 'header'
            return 'option'
        if OVERFLOW.fullmatch(text):
            return 'overflow'
        return 'desc' if start > col else 'other'

    rows, blanks, i = [], 0, at
    while i >= low:  # Up to the list's first row; ↑ marks rows hidden above.
        row_kind = kind(i)
        if row_kind in {'other', 'cursor'} or row_kind == 'blank' and blanks:
            break
        blanks = blanks + 1 if row_kind == 'blank' else 0
        rows.insert(0, (i, row_kind))
        if row_kind == 'overflow':
            break
        i -= 1
    blanks, i = 0, at + 1
    while i < hint_at:
        row_kind = kind(i)
        if row_kind in {'other', 'cursor'} or row_kind == 'blank' and blanks:
            break
        blanks = blanks + 1 if row_kind == 'blank' else 0
        rows.append((i, row_kind))
        if row_kind == 'overflow':
            break
        i += 1
    if any(row_kind == 'cursor' for _, row_kind in rows):
        return None
    while rows and rows[0][1] != 'option' and rows[0][1] != 'overflow':
        rows.pop(0)
    # Notes, links and previews may sit between a list and its hints, never another list.
    if any(CURSOR_ROW.match(row) for row in lines[(rows[-1][0] if rows else at)+1:hint_at]) or hint_at - (rows[-1][0] if rows else at) > 14:
        return None
    toggles = any(re.match(r'space', keys, re.I) and re.match(r'(?:toggle|select)', action, re.I) for keys, action in parsed)
    options, selected, overflow = [], None, []
    for i, row_kind in rows:
        text = lines[i]
        if row_kind == 'overflow':
            overflow.append(text.strip())
        elif row_kind == 'desc' and options:
            options[-1]['description'] = (options[-1]['description'] + ' ' + text.strip()).strip()[:2000]
            if positions:
                options[-1]['row_end'] = i + 1
        elif row_kind == 'option':
            label = text[re.match(r'^\s*(?:[❯›>▶►↑↓]\s+)?', text).end():]
            number = re.match(r'(?:(?P<check>' + CHECKBOX + r')\s*)?(?P<number>\d{1,2})[.)]\s+', label)
            if number:
                label = (number['check'] + ' ' if number['check'] else '') + label[number.end():]
            parts = re.split(r'\s{30,}', label, maxsplit=1)[0]  # A side preview is not part of the choice.
            parts = re.split(r'\s{2,}', parts, maxsplit=1)
            mark = LIST_MARK.match(parts[0])
            on = bool(mark and (mark['tick'] in tuple('xX✔✓') if mark['tick'] is not None else mark['mark'] in '☑☒◼■◉●✔✓'))
            # Outside a toggle list a leading ✔ marks the current or enabled entry.
            current = bool(mark and not toggles and mark['mark'] in ('✔', '✓'))
            item = {'number': int(number['number']) if number else len(options) + 1,
                    'label': parts[0][mark.end() if mark and (toggles or current) else 0:].strip()[:500],
                    'description': parts[1].strip()[:2000] if len(parts) > 1 else '', 'checked': on and toggles,
                    'checkbox': bool(mark and toggles), **({'current': True} if current else {})}
            if i == at:
                selected = len(options)
            if positions:
                item.update(row=i, row_end=i + 1)
            options.append(item)
    # A short pane shows only part of a picker (even one row); ↑/↓ reveal the rest.
    if selected is None or len(options) > 60 or len({item['number'] for item in options}) != len(options):
        return None
    title = heading(lines, rows[0][0], top)[1]
    keys = hint_keys(parsed)
    choose = next((item['key'] for item in keys for keys_text, action in parsed
                   if item['label'] == action[:80] and re.match(r'(?:select|confirm|continue|open|view|resume|choose|pick|set)', action, re.I)), 'enter')
    multi = toggles and any(item['checkbox'] for item in options)
    purpose = 'login' if re.search(r'log ?in method|sign in|how you want to use codex', title, re.I) else 'permission' if re.search(r'Trust this folder\?', title) else 'menu'
    return {'kind': 'multi' if multi else 'single', 'generic': True, 'notify': False, 'purpose': purpose,
            **({'permission_kind': 'workspace'} if purpose == 'permission' else {}),
            'title': title or lines[at].strip(), 'options': options, 'selected': selected, 'tabs': '', 'progress': '',
            'text': '\n'.join(lines[top if top is not None else rows[0][0]:hint_at]).strip()[:10000],
            'footer': '\n'.join(lines[hint_at:]).strip()[:1000], 'keys': keys,
            'select_key': {'enter': 'Enter', 'space': 'Space'}.get(choose, choose if len(choose) == 1 else 'Enter'),
            **({'overflow': ' · '.join(overflow)} if overflow else {})}


def hint_panel(lines, hint_at, parsed):
    """A dialog with key hints but no list, e.g. status, path entry or a search box."""
    keys = hint_keys(parsed)
    if not any(item['key'] in {'enter', 'escape', 'q'} for item in keys):
        return None
    top = dialog_top(lines, hint_at)
    edge = top is not None
    if not edge:
        # Without a dialog edge only an explicit "Press Enter to retry" prompt ends a live screen.
        if not re.match(r'\s*press\s', lines[hint_at], re.I):
            return None
        top = heading(lines, hint_at, None)[0]
    # The welcome logo above Claude's first-run prompts is decoration, not text to read.
    body = [row for row in lines[top:hint_at] if edge or not re.fullmatch(r'[\s█▓▒░▄▀▐▌*.·]+', row) or not row.strip()]
    # Choices without a visible cursor are mid-redraw or stale unless a search box holds the focus.
    # A bare "Press Enter" screen may number its notes; those are prose, not choices.
    if edge and any(OPTION.match(row) or CONFIRM_OPTION.fullmatch(row) for row in body) and not any(re.match(r'\s*[│┃]\s', row) for row in body):
        return None
    typing = any(re.fullmatch(r'type', key, re.I) for key, _ in parsed) or any(re.match(r'\s*[│┃]\s', row) for row in body)
    submit = typing and not any(re.fullmatch(r'type', key, re.I) for key, _ in parsed)
    rows = [row for row in body if row.strip() and not re.fullmatch(r'\s*[╭╰][─━]+[╮╯]?\s*', row)]
    if not edge:
        # A bare prompt is named by the first row of the paragraph right above it.
        end = max((i for i in range(top, hint_at) if lines[i].strip()), default=top)
        start = end
        while start > top and lines[start-1].strip():
            start -= 1
        rows = [lines[start]] if lines[start].strip() else rows
    title = re.sub(r'^\s*[│┃]\s?', '', rows[0] if rows else '').strip()
    return {'kind': 'panel', 'generic': True, 'notify': False, 'purpose': 'panel', 'title': title or lines[hint_at].strip(),
            'options': [], 'selected': None, 'tabs': '', 'progress': '', 'text': '\n'.join(body).strip()[:10000],
            'footer': '\n'.join(lines[hint_at:]).strip()[:1000], 'keys': keys,
            **({'input': {'secret': False, 'submit': submit}} if typing else {})}


def dialog(source, positions=False, cursor=None):
    source = source.replace('\x00', '')
    raw = [line.rstrip() for line in source.splitlines()]
    lines = [ESCAPE.sub('', line).rstrip() for line in raw]
    # The cursor row from tmux counts screen rows; -J joins only rows above it.
    cursor_line = len(lines) - cursor[2] + cursor[1] if cursor else None
    while lines and not lines[-1].strip():
        lines.pop()
    raw = raw[:len(lines)]
    picker=native_model_picker(lines,positions)
    if picker is not None:return picker
    trust = workspace_trust(lines, positions)
    if trust is not None:
        return trust
    permission = confirmation(lines, positions, raw)
    if permission is not None:
        return permission
    frame = question(lines, positions)
    if frame is not None:
        return frame
    frame = login_frame(lines, OSC8_LINK.findall(source)) or terminal_prompt(lines, cursor_line, positions)
    if frame is not None:
        return frame
    found = bottom_hints(lines)
    if found is None:
        # Claude's first-run theme and login pickers show no key hints at all.
        known = next((i for i in range(len(lines)-1, max(-1, len(lines)-40), -1)
                      if re.fullmatch(r'\s*(?:Select login method:|Choose the text style that looks best with your terminal)\s*', lines[i])), None)
        frame = cursor_list(lines, styled(raw), len(lines), [('enter', 'select')], positions, edge=False) if known is not None else None
        return {**frame, 'title': lines[known].strip(), 'footer': ''} if frame else None
    # Only the current native dialog is actionable; quoted/fenced examples are not.
    fence = None
    for row in lines[:found[0]]:
        match = re.match(r'^\s*(?:[•●⏺]\s+)?(`{3,}|~{3,})(.*)$', row)
        if match:
            if fence is None:
                fence = match[1]
            elif not match[2].strip() and match[1][0] == fence[0] and len(match[1]) >= len(fence):
                fence = None
    if fence is not None:
        return None
    return cursor_list(lines, styled(raw), found[0], found[2], positions) or hint_panel(lines, found[0], found[2])


def question(lines, positions=False):
    """AskUserQuestion, Codex questions and footer-confirmed numbered menus."""
    tabs_in_screen = next((i for i in range(len(lines) - 1, -1, -1) if ('Submit' in lines[i] and re.search(r'[☐☑☒✔✓]', lines[i])) or re.fullmatch(r'\s*(?:[☐☑☒✔✓]\s*)?\[\s+[^\]\n]+\s+\]\s*', lines[i]) or re.fullmatch(r'\s*[☐☑☒]\s+(?!\d+[.)])\S.*',lines[i])), None)
    tail = [OPTION.match(row) for row in lines[-2:]]
    # Claude's final review has numbered Submit/Cancel actions but no key footer.
    review = (tabs_in_screen is not None and 'Review your answers' in [row.strip() for row in lines]
              and 'Ready to submit your answers?' in [row.strip() for row in lines]
              and len(tail) == 2 and all(tail)
              and [match['label'].strip() for match in tail] == ['Submit answers', 'Cancel']
              and sum(bool(match['active']) for match in tail) == 1)
    footer = '\n'.join(lines[-4:])
    menu = bool(lines and MENU_FOOTER.fullmatch(lines[-1]))
    codex_at = next((i for i in range(len(lines) - 1, -1, -1) if re.fullmatch(r'\s*Question\s+\d+/\d+(?:\s+\([^\n]*\))?(?:\s*·.*)?\s*', lines[i], re.I)), None)
    codex = (codex_at is not None and re.search(r'enter\s+to\s+submit\s+answer', footer, re.I)
             and re.search(r'esc\s+to\s+interrupt', footer, re.I))
    if not review and not menu and not (re.search(r'Enter\s+to\s+(?:select|confirm|submit|accept|continue|set as default)', footer, re.I)
                           and (codex or re.search(r'Esc(?:ape)?\s+to\s+(?:cancel|exit|close)', footer, re.I))):
        return None
    footer_at = len(lines) if review else len(lines) - 1 if menu else next((i for i in range(max(0, len(lines) - 4), len(lines)) if re.search(r'Enter\s+to\s+', lines[i], re.I)), len(lines))
    if review:
        footer = ''
    selected_line = next((i for i in range(footer_at - 1, -1, -1) if (match := OPTION.match(lines[i])) and match['active']), None)
    if codex and selected_line is not None and selected_line <= codex_at:
        selected_line = None
    tabs_at = tabs_in_screen
    anchor = codex_at if codex else tabs_at if tabs_at is not None else selected_line
    if anchor is None:
        return None
    start = next((i + 1 for i in range(anchor - 1, -1, -1) if RULE.fullmatch(lines[i]) or BORDER.match(lines[i])), 0)
    if codex:
        start = codex_at + 1
    end = next((i for i in range((selected_line if selected_line is not None else anchor) + 1, footer_at) if RULE.fullmatch(lines[i])), footer_at)
    if codex and selected_line is None:
        end = next((i for i in range(start, end) if re.match(r'^\s*[›❯>]\s*', lines[i])), end)
    if menu:
        # Native Codex menus sit below scrollback without a separator. Take only
        # the final consecutive numbered list and its immediately preceding title.
        candidates = [(i, match) for i in range(footer_at) if (match := OPTION.match(lines[i]))]
        if not candidates:
            return None
        expected, first = int(candidates[-1][1]['number']), None
        for index, match in reversed(candidates):
            if int(match['number']) != expected:
                break
            if expected == 1:
                first = index
                break
            expected -= 1
        if first is None or selected_line is None or selected_line < first:
            return None
        start = next((i for i in range(first - 1, -1, -1) if lines[i].strip()), first)
        end = footer_at
    model_at = next((i for i in range(start, footer_at) if re.fullmatch(r'\s*(?:Select|Choose) (?:model|reasoning effort)\s*', lines[i], re.I)), None)
    if model_at is not None and not codex and tabs_at is None:
        start, end = model_at, footer_at
    block = lines[start:end]
    if not block:
        return None
    options, title, selected, effort, overflow, submit = [], [], None, None, '', None
    for offset, row in enumerate(block):
        if not row.strip() or row == (lines[tabs_at] if tabs_at is not None else None):
            continue
        effort_match = re.fullmatch(r'\s*[◐◑◒◓◔◕◖◗◉○●]?\s*(Low|Medium|High|xHigh|Extra|Max|Ultra)\s+effort(?:\s+\(([^)]+)\))?\s*[←↔].*', row, re.I)
        if model_at is not None and effort_match:
            effort = {'level': effort_match[1], 'note': effort_match[2] or '', 'adjustable': True}
            continue
        if model_at is not None and re.fullmatch(r'\s*(?:…|\.\.\.)\s*\+\d+\s+models?\s*', row):
            overflow = row.strip()
            continue
        match = OPTION.match(row)
        if match:
            label = match['label']
            label_parts = re.split(r'\s{2,}', label, maxsplit=1) if codex or menu or model_at is not None else [label]
            label = label_parts[0]
            checkbox = re.match(r'^(?:\[(?P<tick>[ xX✔✓])\]|(?P<mark>[☐☑☒◻◼□■✔✓]))\s*', label)
            checked = bool(checkbox and ((checkbox['tick'] or '').lower() in {'x', '✔', '✓'} or checkbox['mark'] in {'☑', '☒', '◼', '✔', '✓'}))
            if match['check']:
                checked = match['check'] in {'[x]', '[X]', '[✔]', '[✓]', '☑', '☒', '◼', '■', '✔', '✓'}
            if checkbox:
                label = label[checkbox.end():]
            if match['active']:
                if selected is not None:
                    return None
                selected = len(options)
            options.append({'number': int(match['number']), 'label': label[:500], 'description': label_parts[1][:2000] if len(label_parts) > 1 else '', 'checked': checked, 'checkbox': bool(checkbox or match['check'])})
            if positions:
                if len(options) > 1:
                    options[-2]['row_end'] = start + offset
                options[-1].update(row=start+offset, row_end=start+offset+1)
        elif options and submit is None and (found := re.fullmatch(r'\s*(?P<active>[❯›>])?\s*Submit\s*', row)):
            # Newer multi-select questions submit from a row after the choices; Enter only toggles.
            submit = len(options)
            if found['active']:
                if selected is not None:
                    return None
                selected = submit
        elif options:
            options[-1]['description'] = (options[-1]['description'] + ' ' + row.strip()).strip()[:2000]
            if positions:
                options[-1]['row_end'] = start+offset+1
        else:
            title.append(re.sub(r'^\s*[│┃]\s*', '', row))
    if len(options) > 30 or len({item['number'] for item in options}) != len(options):
        return None
    multi = bool(re.search(r'Space\s+(?:to\s+)?(?:select|toggle)', footer, re.I) or any(item['checkbox'] for item in options))
    kind = 'review' if review else 'input' if codex and not options else 'multi' if multi else 'single' if options else 'review'
    title_text = '\n'.join(title).strip()[:3000] or '선택한 답변을 확인해 주세요.'
    purpose = bool(not codex and tabs_at is None and re.search(r'(?:select|choose|change|switch|pick|current).{0,30}(?:model|reasoning|effort)|(?:model|reasoning|effort).{0,30}(?:select|choose|level)|^(?:Model|Reasoning effort)$|모델|추론 수준', title_text, re.I))
    custom = next((item['number'] for item in options if re.fullmatch(r'Type something\.?', item['label'], re.I)), None)
    chat = next((int(match['number']) for row in lines[end:footer_at] if (match := OPTION.match(row)) and match['label'].strip()=='Chat about this'), None)
    draft = ''
    if kind == 'input':
        draft = next((re.sub(r'^\s*[›❯>]\s*', '', row).strip() for row in lines[end:footer_at] if re.match(r'^\s*[›❯>]', row)), '')
    return {'kind': kind, 'title': title_text,
            'options': options, 'selected': selected, 'tabs': lines[tabs_at].strip() if tabs_at is not None else '',
            'text': '\n'.join(block).strip()[:10000], 'footer': footer.strip()[:1000],
            'progress': lines[codex_at].strip() if codex else '',
            **({'effort': effort} if effort else {}),
            **({'overflow': overflow} if overflow else {}),
            **({'custom_choice': custom} if custom is not None else {}),
            **({'chat_choice': chat} if chat is not None else {}),
            **({'submit_row': True} if submit is not None else {}),
            **({'input_empty': not draft} if kind == 'input' else {}),
            **({'purpose': 'model', 'select_key': 's' if re.search(r's to use this session only|\bs session\b', footer) else 'Enter'} if purpose else {})}

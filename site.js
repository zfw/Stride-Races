'use strict';
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const button = (text, action, cls) => {
  const b = el('button', text, cls);
  b.onclick = action;
  return b;
};
const anchor = (label, href) => {
  const a = el('a', label);
  a.href = href;
  a.rel = 'noreferrer';
  return a;
};
const pad = n => String(n).padStart(2, '0');
const today = new Intl.DateTimeFormat('sv-SE', {timeZone:'Asia/Shanghai'}).format(new Date());
let races = [], assets = {}, scope = 'month', kind = '', ym = today.slice(0,7), chosen = '';
const mKey = () => $('year').value + '-' + $('month').value;
const inMonth = r => r.first ? r.first <= ym+'-31' && r.last >= ym+'-01' : r.day.startsWith(ym);
const onDay = (r, d) => r.first <= d && r.last >= d;
const pending = r => !/^\d{4}-\d\d/.test(r.day);
const time = t => t.replace('T',' ').replace(':00+08:00',' 北京时间');
const status = r => {
  const t = r.timing;
  if (t.cancelled) return '已取消';
  if (r.last < today) return '已结束';
  if (onDay(r,today)) return '比赛期间';
  const later = (s, end=false) => s.length === 10 ? (end ? s >= today : s > today) : Date.parse(s) > Date.now();
  if (t.open && later(t.open)) return '未开放';
  if (t.close && !later(t.close,true)) return !t.draw ? '报名截止' : later(t.draw) ? '等待抽签' : '已到抽签公布日';
  if (t.open) return t.close ? '报名中' : '报名已开始';
  return t.close ? '仅知截止时间' : '报名待确认';
};

function collect(data) {
  assets = data.assets || {};
  const map = new Map();
  for (const item of data.items) {
    if (item.isSummary) continue;
    const key = item.eventKey || item.id;
    if (!map.has(key)) map.set(key, {...item,key,news:[],divisions:[]});
    const r = map.get(key);
    r.news.push(item);
    r.divisions.push(...item.groups || []);
    r.timing ||= item.timing;
    r.organizer ||= item.organizer;
  }
  races = Array.from(map.values());
  for (const r of races) {
    r.timing ||= {};
    r.organizer ||= '运营方待确认';
    r.search = r.news.flatMap(n => [n.race,n.day,n.detail,n.host,n.organizer,n.source,n.timing?.note]).join(' ').toLowerCase();
    r.state = status(r);
    r.order = r.first || (pending(r) ? '9999' : r.day.slice(0,7)+'-99');
  }
  races.sort((a,b) => a.order.localeCompare(b.order) || a.race.localeCompare(b.race,'zh'));
  for (const [id,field] of [['org','organizer'],['state','state']]) {
    const values = [...new Set(races.map(r => r[field]))].sort((a,b) => a.localeCompare(b,'zh'));
    for (const v of values) $(id).add(new Option(v,v));
  }
  const upcoming = races.find(r => r.last >= today);
  if (upcoming && !races.some(inMonth)) ym = upcoming.first.slice(0,7);
  const years = [today.slice(0,4), ...races.filter(r => !pending(r)).flatMap(r => [r.day.slice(0,4),(r.last || r.day).slice(0,4)])].map(Number);
  for (let y=Math.min(...years); y<=Math.max(...years); y++) $('year').add(new Option(y+'年',y));
  for (let m=1;m<=12;m++) $('month').add(new Option(m+'月',pad(m)));
  $('checked').textContent = '共 ' + races.length + ' 场 · 更新于 ' + data.checked;
}

function matches(r) {
  const idx = $('distance').selectedIndex;
  return (!kind || r.kind === kind) && (!$('org').value || r.organizer === $('org').value)
    && (!$('state').value || r.state === $('state').value)
    && r.search.includes($('query').value.trim().toLowerCase())
    && (!idx || r.divisions.some(g => {
      const km = g.km ?? ({'半程马拉松':21.0975,'全程马拉松':42.195})[g.name];
      return km > 0 && km >= [0,0,20,50,100][idx] && km < [0,20,50,100,Infinity][idx];
    }));
}

function monthGrid(monthly) {
  const [year,month] = ym.split('-');
  $('year').value = year;
  $('month').value = month;
  $('prev').disabled = !$('year').selectedIndex && month === '01';
  $('next').disabled = $('year').selectedIndex === $('year').length-1 && month === '12';
  const grid = $('grid');
  grid.replaceChildren(...[...'一二三四五六日'].map(n => el('span',n)));
  const offset = (new Date(+year,+month-1,1).getDay()+6)%7;
  for (let i=0; i<offset; i++) grid.append(el('div'));
  for (let n=1; n<=new Date(+year,+month,0).getDate(); n++) {
    const d = ym+'-'+pad(n);
    const rows = monthly.filter(r => onDay(r,d));
    const cell = button(n, () => show('month', chosen === d ? '' : d));
    cell.setAttribute('aria-pressed',d === chosen);
    cell.setAttribute('aria-label',d+'，'+rows.length+' 场');
    const marks = el('small');
    if (rows.some(r => r.kind === '越野')) marks.append(el('i'));
    if (rows.some(r => r.kind === '马拉松')) marks.append(el('i','','road'));
    if (rows.length) marks.append(rows.length);
    cell.append(marks);
    grid.append(cell);
  }
  const tentative = monthly.filter(r => !r.first).length;
  $('monthCount').textContent = monthly.length+' 场赛事'+(tentative ? ' · '+tentative+' 场仅公布月份' : '');
}

function row(r) {
  const card = button('', () => { location.hash = r.key; }, 'event');
  const day = el('div',null,'date');
  day.append(el('b',r.first?.slice(-2) || '—'), pending(r) ? '待定' : Number(r.day.slice(5,7))+' 月');
  const info = el('div',null,'info');
  const type = el('span',r.kind,'type'+(r.kind==='马拉松' ? ' road' : ''));
  type.prepend(el('i','',r.kind==='马拉松' ? 'road' : ''));
  const groups = [...new Set(r.divisions.map(g => g.name))];
  const extra = [r.organizer !== '运营方待确认' ? r.organizer : r.host,groups.slice(0,4).join(' / ')].filter(Boolean);
  info.append(type,el('small','  ·  '+r.day+'  ·  '),el('small',r.state,r.state==='报名中'?'active':''),
    el('strong',r.race),el('div',extra.join(' · '),'meta'));
  card.append(day,info,el('span','›','arrow'));
  return card;
}

function show(mode, day='') {
  scope = mode;
  chosen = day;
  const filtered = races.filter(matches);
  const monthly = filtered.filter(inMonth);
  monthGrid(monthly);
  const list = mode==='all' ? filtered : mode==='pending' ? filtered.filter(pending) :
    day ? monthly.filter(r => onDay(r,day)) : monthly;
  $('heading').textContent = mode==='all' ? '全部日期' : mode==='pending' ? '日期待定' :
    ym.slice(0,4)+' 年 '+Number(ym.slice(-2))+' 月'+(day ? ' '+Number(day.slice(-2))+' 日' : '');
  $('whole').hidden = !day && mode==='month';
  $('count').textContent = list.length+' 场';
  for (const k of ['pending','all']) $(k).setAttribute('aria-pressed',mode===k);
  $('races').replaceChildren(...list.map(row));
  if (!list.length) $('races').append(el('p','没有符合条件的赛事。'),button('清除筛选，查看全部赛事',() => reset('all')));
}

function copy(url, label) {
  const b = button(label, async () => {
    try { await navigator.clipboard.writeText(url); b.textContent='已复制'; }
    catch { window.prompt('复制链接',url); }
  });
  return b;
}
function openPanel(...parts) {
  $('body').replaceChildren(...parts);
  if (!$('modal').open) $('modal').showModal();
  $('modal').scrollTop = 0;
}
function subscribe() {
  openPanel(el('h2','订阅赛事日历'),el('p','用系统日历订阅，或复制链接添加到其他日历。选择一个分类即可，全部赛事已包含越野跑和马拉松。'));
  for (const [slug,label] of [['all','全部赛事'],['trail','越野跑'],['marathon','马拉松']]) {
    const line = el('div',null,'sub');
    const url = new URL('calendar/'+slug+'.ics', location.href).href;
    line.append(el('b',label),anchor('订阅',url.replace(/^https?:/,'webcal:')),copy(url,'复制链接'),anchor('下载 ICS',url));
    $('body').append(line);
  }
  $('body').append(el('p','只收录日期明确的比赛。订阅按日历客户端的频率刷新，下载后导入只保留当次内容。','meta'));
}
function detail() {
  const r = races.find(r => r.key === location.hash.slice(1));
  if (!r) { $('modal').close(); return; }
  openPanel(el('h2',r.race),el('p',[r.kind,r.day,r.state].join(' · '),'active'),el('p',r.organizer));
  const add = (...nodes) => $('body').append(...nodes);
  if (r.host) add(el('p','主办 · '+r.host));
  for (const [k,n] of [['open','报名开始'],['close','报名截止'],['draw','公布抽签'],['start','比赛发枪']]) {
    if (r.timing[k]) add(el('p',n+'　'+time(r.timing[k])));
  }
  if (r.timing.note) add(el('p',r.timing.note));
  if (r.timing.source) add(anchor('时间公告 ↗',r.timing.source));
  for (const item of r.news) {
    add(el('h3',item.topic),el('p',item.detail),anchor((item.official?'官方':'资料来源')+' · '+item.source+' ↗',item.link));
    for (const g of item.groups || []) {
      add(el('h3',[g.name,g.km && g.km+' km',g.gain && '爬升 '+g.gain+' m'].filter(Boolean).join(' · ')));
      if (g.start) add(el('p','发枪 · '+time(g.start)));
      if (g.course) add(el('p',g.course));
      if (g.kit?.length) {
        const ul = el('ul');
        ul.append(...g.kit.map(k => el('li',k)));
        add(el('b','强制装备'),ul);
      }
      for (const f of g.files || []) if (assets[f]) add(anchor(f.startsWith('kit-')?'强装原件 ↗':'赛道原件 ↗',assets[f]));
    }
  }
  const share = copy(location.href,'复制赛事链接');
  share.className='primary';
  add(share);
}
function setKind(b) {
  for (const node of $('kinds').children) node.setAttribute('aria-pressed', node===b);
  kind = b.textContent==='全部' ? '' : b.textContent.replace('越野跑','越野');
}
function reset(mode) {
  for (const k of ['query','org','distance','state']) $(k).value='';
  setKind($('kinds').firstElementChild);
  show(mode);
}
$('subscribe').onclick = subscribe;
$('close').onclick = () => $('modal').close();
$('modal').onclose = () => { if (location.hash) history.replaceState(null,'',location.pathname); };
window.onhashchange = detail;
async function start() {
  try {
    const resp = await fetch('api/races.json',{cache:'no-cache'});
    if (!resp.ok) throw Error();
    collect(await resp.json());
    for (const b of $('kinds').children) b.onclick = () => { setKind(b); show(scope); };
    for (const k of ['year','month']) $(k).onchange = () => { ym=mKey(); show('month'); };
    for (const k of ['org','state','distance']) $(k).onchange = () => show($(k).value?'all':scope);
    $('query').oninput = () => show($('query').value.trim() ? 'all' : 'month');
    for (const [k,delta] of [['prev',-1],['next',1]]) $(k).onclick = () => {
      const [year,month] = ym.split('-').map(Number);
      ym = new Date(Date.UTC(year,month-1+delta,1)).toISOString().slice(0,7);
      show('month');
    };
    $('today').onclick = () => { ym=today.slice(0,7); show('month'); };
    $('whole').onclick = () => show('month');
    $('all').onclick = () => show('all');
    $('pending').onclick = () => show('pending');
    $('reset').onclick = () => reset('month');
    show('month');
    if (location.hash) detail();
  } catch {
    $('races').replaceChildren(el('p','赛历加载失败，请检查网络。'),button('重新载入',()=>location.reload()));
  }
}
start();

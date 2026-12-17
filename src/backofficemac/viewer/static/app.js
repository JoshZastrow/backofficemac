// bom view: an episode list and one episode's replay. Read-only; every recorded string goes in as text.
'use strict'
const $ = id => document.getElementById(id)
const S = {list: null, ep: null, id: null, n: 0, before: false, tab: 'Actions', row: null, timer: 0}
const cache = {}

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag)
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v)
    else if (k === 'class') e.className = v
    else e.setAttribute(k, v === true ? '' : v)
  }
  for (const k of kids.flat(Infinity)) if (k !== null && k !== undefined && k !== false) e.append(k instanceof Node ? k : String(k))
  return e
}
const btn = (text, on, pressed, cls) => el('button', {class: cls, 'aria-pressed': pressed === undefined ? null : String(!!pressed), onclick: on}, text)
const clock = t => Math.floor(t / 60) + ':' + String(Math.floor(t % 60)).padStart(2, '0')
const unwrap = t => t.replace(/(?<!\n)\n(?!\n|\s*- )\s*/g, ' ')  // join hard-wrapped lines; keep paragraphs and list items
const verb = n => n.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase())
const LABEL = {success: ['✓', 'green'], partial: ['◐', 'gold'], fail: ['×', 'red'], tampered: ['×', 'red'],
  sandbox_lost: ['×', 'red'], masked: ['–', 'gray']}

function args(a) {
  if (!a) return ''
  const x = a.args || {}
  if (a.name === 'left_click_drag') return (x.start_coordinate || []).join(', ') + ' → ' + (x.coordinate || []).join(', ')
  if (a.name === 'scroll') return x.scroll_direction + ' ' + x.scroll_amount + (x.coordinate ? ' at ' + x.coordinate.join(', ') : '')
  if (a.name === 'zoom') return 'region ' + (x.region || []).join(', ')
  if (x.coordinate) return x.coordinate.join(', ') + (x.text ? ' + ' + x.text : '')
  if (typeof x.text === 'string') return x.text.replaceAll('\t', '  ·  ').trimEnd() + (x.repeat > 1 ? ' ×' + x.repeat : '')
  if (x.duration !== undefined) return x.duration + ' s'
  return Object.keys(x).length ? JSON.stringify(x) : ''
}
function label(r) {
  const [sym, cls] = LABEL[r.label] || ['?', 'gray']
  const score = typeof r.reward === 'number' ? ' · ' + r.reward.toFixed(2) : ''
  return el('b', {class: cls, title: typeof r.reward === 'number' ? String(r.reward) : null}, sym + ' ' + (r.label || 'not graded') + score)
}

// ---- routing: #/ is the list, #/e/<id>/<action>/<tab>/<a|b> is a replay -------------------------------
function readHash() {
  const p = location.hash.replace(/^#\/?/, '').split('/')
  if (p[0] === 'e' && p[1]) {
    S.id = p[1]; S.n = Math.max(0, parseInt(p[2] || '0', 10) || 0)
    S.tab = ['Actions', 'Checks', 'Output', 'Task'].includes(p[3]) ? p[3] : 'Actions'
    S.before = p[4] === 'b'
  } else S.id = null
}
function writeHash() {
  const h = S.id ? `#/e/${S.id}/${S.n}/${S.tab}/${S.before ? 'b' : 'a'}` : '#/'
  if (location.hash !== h) history.replaceState(null, '', h)
}
async function route() {
  readHash(); stop()
  if (!S.id) return drawList()
  if (!cache[S.id]) {
    const r = await fetch('/api/episode/' + S.id)
    if (!r.ok) { S.id = null; return drawList() }
    cache[S.id] = await r.json()
  }
  S.ep = cache[S.id]; S.n = Math.min(S.n, S.ep.actions.length); draw()
}
function open(id) { location.hash = `#/e/${id}/0/Actions/a` }

// ---- the episode list (a plain table until the Overview arrives) --------------------------------------
async function drawList() {
  if (!S.list) S.list = await (await fetch('/api/episodes')).json()
  nav('Traces'); $('where').textContent = S.list.length + ' episodes'
  const cols = ['Run', 'Episode', 'Task', 'Seed', 'Policy', 'Actions', 'Stop', 'Label · Reward']
  const rows = S.list.map(r => el('tr', {tabindex: 0, onclick: () => open(r.id), onkeydown: e => e.key === 'Enter' && open(r.id)},
    el('td', {class: 'mono'}, r.run), el('td', {class: 'mono'}, r.name), el('td', {}, r.task ?? '—'), el('td', {}, r.seed ?? '—'),
    el('td', {}, r.policy), el('td', {}, r.actions), el('td', {}, r.stop || 'open'), el('td', {}, label(r))))
  $('main').replaceChildren(el('div', {class: 'wrap'}, el('div', {class: 'eyebrow'}, 'Traces'), el('h1', {}, 'Episodes'),
    el('div', {class: 'tbl'}, el('table', {}, el('thead', {}, el('tr', {}, cols.map(c => el('th', {}, c)))), el('tbody', {}, rows)))))
}
function nav(current) {
  $('nav').replaceChildren(btn('Traces', () => { location.hash = '#/' }, current === 'Traces'))
}

// ---- replay -------------------------------------------------------------------------------------------
const act = n => n ? S.ep.actions[n - 1] : null
function shown(n = S.n, before = S.before) {  // {path, kept} of the frame for action n, or {path: null}
  const a = act(n)
  if (!a) return {path: 'shots/0001.png', kept: S.ep.frames.includes('shots/0001.png')}
  return before ? {path: a.before, kept: a.before_kept} : {path: a.after, kept: a.after_kept}
}
function seek(n, auto) {
  if (!auto) stop()
  S.n = Math.max(0, Math.min(S.ep.actions.length, n))
  if (S.n === S.ep.actions.length) stop()
  draw()
}
function kept(d) {
  S.before = false
  let n = S.n + d
  while (n >= 0 && n <= S.ep.actions.length && !shown(n, false).kept) n += d
  if (n >= 0 && n <= S.ep.actions.length) seek(n); else draw()
}
function stop() { clearInterval(S.timer); S.timer = 0 }
function toggle() {
  if (S.timer) { stop(); return draw() }
  if (S.n === S.ep.actions.length) S.n = 0
  S.before = false
  S.timer = setInterval(() => {
    let n = S.n + 1
    while (n < S.ep.actions.length && !shown(n, false).kept) n++
    seek(n, true)
  }, 1450)
  draw()
}

function frame() {
  const f = shown(), a = act(S.n)
  if (!f.path || !f.kept) {
    const why = !f.path ? ['No frame returned', 'This action returned an error without a screenshot.']
      : ['Frame not retained', f.path + ' is named in the log but not in this folder.']
    return el('div', {class: 'frame'}, el('div', {class: 'empty'}, el('b', {}, why[0]), why[1], el('br'), 'Use Previous frame or Next frame below.'))
  }
  const img = el('img', {alt: `Mac screen ${S.before ? 'before' : 'after'} ${a ? 'action ' + S.n : 'the first action'}`, tabindex: 0,
    src: '/api/frame/' + S.id + '/' + f.path.slice(6, 10), onclick: () => magnify(img), onkeydown: e => e.key === 'Enter' && magnify(img)})
  const box = el('div', {class: 'frame'}, img)
  if (S.before && a && !a.crop) img.addEventListener('load', () => mark(box, img, a))
  return box
}
function mark(box, img, a) {  // the action, drawn in screenshot pixels over the image's fitted bounds
  box.querySelector('svg')?.remove()
  const x = a.args || {}, W = img.naturalWidth, H = img.naturalHeight
  const s = Math.min(box.clientWidth / W, box.clientHeight / H), w = W * s, h = H * s
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg')
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`)
  Object.assign(svg.style, {left: (box.clientWidth - w) / 2 + 'px', top: (box.clientHeight - h) / 2 + 'px', width: w + 'px', height: h + 'px'})
  const add = (tag, at) => { const e = document.createElementNS(ns, tag); for (const k in at) e.setAttribute(k, at[k]); svg.append(e) }
  const dot = ([px, py]) => { add('circle', {cx: px, cy: py, r: 16 / s, fill: 'rgba(48,162,230,.3)'}); add('circle', {cx: px, cy: py, r: 7 / s, fill: '#007bbe', stroke: 'white', 'stroke-width': 2 / s}) }
  const line = (p, q) => add('line', {x1: p[0], y1: p[1], x2: q[0], y2: q[1], stroke: '#82d9ea', 'stroke-width': 3 / s, 'stroke-linecap': 'round'})
  if (a.name === 'zoom' && x.region) {
    const [x0, y0, x1, y1] = x.region
    add('rect', {x: x0, y: y0, width: x1 - x0, height: y1 - y0, fill: 'none', stroke: '#82d9ea', 'stroke-width': 2 / s})
  } else if (a.name === 'left_click_drag' && x.start_coordinate && x.coordinate) {
    line(x.start_coordinate, x.coordinate); dot(x.start_coordinate)
  } else if (a.name === 'scroll' && x.coordinate) {
    const d = {up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0]}[x.scroll_direction] || [0, 0]
    line(x.coordinate, [x.coordinate[0] + d[0] * 40 / s, x.coordinate[1] + d[1] * 40 / s]); dot(x.coordinate)
  } else if (x.coordinate) dot(x.coordinate)
  else return
  box.append(svg)
}
function magnify(img) {
  $('large').replaceChildren(el('img', {alt: 'Enlarged Mac screenshot', src: img.src}))
  $('zoom').showModal()
}
async function openDoc(i) {  // a task input: PDFs in the browser's viewer, anything else as plain text
  const name = S.ep.task.files[i], url = '/api/doc/' + S.id + '/' + i
  const title = el('div', {class: 'eyebrow'}, 'Task input · ' + name)
  if (name.endsWith('.pdf')) $('large').replaceChildren(title, el('iframe', {class: 'doc', src: url, title: name}))
  else $('large').replaceChildren(title, el('pre', {class: 'doc'}, await (await fetch(url)).text()))
  $('zoom').showModal()
}
const docButton = i => btn('▤ ' + S.ep.task.files[i].split('/').pop(), () => openDoc(i), undefined, 'outline doclink')

function fields(ev) {  // the record's starting row beside its exported row, changed cells marked
  const e = S.ep, start = e.task.start, out = e.output
  const cols = (out || start || {columns: []}).columns
  const pick = (t, i) => t && Number.isInteger(i) ? t.rows[i] : null
  const a = pick(start, ev.start), b = pick(out, ev.out)
  const why = (t, i, missing) => !t ? 'not available' : i === 'ambiguous' ? 'several rows match' : i === null ? missing : null
  const aw = why(start, ev.start, 'not in the starting table'), bw = why(out, ev.out, 'row missing from export')
  return el('div', {class: 'fields'},
    el('span', {class: 'h'}, ''), el('span', {class: 'h'}, 'Start'), el('span', {class: 'h'}, 'Export'),
    aw || bw ? [el('span', {}, ''), el('span', {class: aw ? 'gray' : ''}, aw || ''), el('span', {class: bw ? 'red' : ''}, bw || '')] : null,
    !a && !b ? null : cols.map((c, k) => {
      const x = a ? a[k] ?? '' : '', y = b ? b[k] ?? '' : '', changed = a && b && x !== y
      return [el('span', {class: 'h'}, c), el('span', {class: changed ? 'chg' : ''}, a ? x || '∅' : '—'),
        el('span', {class: changed ? 'chg' : ''}, b ? y || '∅' : '—')]
    }))
}

function rail() {
  const e = S.ep, checks = e.reward.checks || []
  if (S.tab === 'Actions') return [0, ...e.actions.map(a => a.n)].map(n => {
    const a = act(n)
    return el('button', {class: 'event', 'aria-pressed': String(n === S.n), onclick: () => { S.before = false; seek(n) }},
      el('small', {}, a ? `Action ${n} · ${clock(a.t)}` : 'Start'), ' ',
      a && a.after_kept ? el('small', {class: 'cyan', title: 'Frame retained'}, '▣') : a && a.ok === false ? el('small', {class: 'red'}, 'Error') : null,
      el('b', {}, a ? verb(a.name) : 'Starting screen'), el('code', {}, args(a)),
      a && a.ok === false && n === S.n && a.error ? el('span', {class: 'err'}, a.error) : null)
  })
  if (S.tab === 'Checks') {
    if (!checks.length) return el('div', {class: 'note'}, e.reward.masked ? 'Masked: ' + e.reward.masked + '. Not scored.' : 'No grade recorded.')
    const sorted = checks.slice().sort((p, q) => p.ok - q.ok)
    return [el('div', {class: 'eyebrow'}, `${checks.filter(c => c.ok).length} of ${checks.length} checks passed`),
      ...sorted.map(c => {
        const ev = e.evidence[c.name] || {key: '', start: null, out: null, docs: []}
        return el('div', {class: 'check', 'aria-current': String(S.row === c.name)},
          el('span', {class: c.ok ? 'green' : 'red'}, c.ok ? '✓ Pass' : '× Fail'),
          el('p', {}, el('strong', {}, c.name)), c.detail ? el('small', {}, 'Grader: ' + c.detail) : null,
          fields(ev),
          ev.docs.length ? el('div', {class: 'row docs'}, ev.docs.map(docButton)) : null,
          e.output && Number.isInteger(ev.out) ? btn('Find in export', () => { S.tab = 'Output'; S.row = c.name; draw() }, undefined, 'outline') : null)
      }),
      el('div', {class: 'note'}, 'Start is the table copied into the VM; Export is what the grader read (out.csv). ',
        'Changed cells are marked. ', btn('Last action', () => { S.before = false; seek(e.actions.length) }, undefined, 'outline'))]
  }
  if (S.tab === 'Output') {
    if (!e.output) return el('div', {class: 'note'}, 'No exported table (out.csv) in this folder.')
    const absent = checks.filter(c => !c.ok && (e.evidence[c.name] || {}).out === null)
    const want = S.row && (e.evidence[S.row] || {}).out
    const cards = e.output.rows.map((r, i) => el('div', {class: 'check', 'aria-current': String(want === i), id: 'row' + i},
      el('strong', {}, r[0]), el('p', {}, r[1] ?? ''), el('small', {}, r.slice(2).join(' · '))))
    return [el('div', {class: 'eyebrow'}, `out.csv · ${e.output.rows.length} rows · ${e.output.columns.join(', ')}`),
      ...absent.map(c => el('div', {class: 'check red', 'aria-current': String(S.row === c.name)}, e.evidence[c.name].key + ' · Row missing from export')),
      S.row && want === 'ambiguous' ? el('div', {class: 'check gold'}, 'Several rows match ' + e.evidence[S.row].key) : null, ...cards]
  }
  const h = e.header, t = e.task, from = e.sources.inputs_from
  const origin = {here: null, local: 'From the full record of this episode in the runs folder.',
    regenerated: 'Made again from the task and seed. The digest matches the one this episode logged, so these are the inputs the agent had.'}
  return el('div', {class: 'note'}, el('div', {class: 'eyebrow'}, 'Task instance'),
    el('strong', {}, `${h.task ?? '?'} · Seed ${h.seed ?? '?'}`),
    from in origin ? (origin[from] && el('p', {class: 'gray'}, origin[from])) : el('p', {class: 'gold'}, 'Inputs not available: ' + from + '.'),
    t.instruction !== null ? el('p', {class: 'instruction'}, unwrap(t.instruction)) : null,
    t.files.length ? [el('small', {}, 'Files copied into the VM'), el('div', {class: 'docs'}, t.files.map((_, i) => docButton(i)))] : null,
    el('small', {}, 'Task digest'), el('br'), el('code', {}, h.digest ?? '—'), el('br'),
    el('small', {}, 'Package version'), el('br'), el('code', {}, h.version ?? '—'), el('br'),
    el('small', {}, 'Image'), el('br'), el('code', {}, h.build ?? h.golden ?? '—'), el('br'),
    el('small', {}, `${e.actions.length} actions · limit ${h.max_steps ?? '?'} steps · ${e.frames.length} frames`))
}

function draw() {
  const e = S.ep, h = e.header, a = act(S.n), f = shown(), focusRange = document.activeElement?.type === 'range'
  nav('Traces'); $('where').textContent = e.name
  const top = el('div', {class: 'bar'}, el('b', {}, h.task ?? e.name), el('small', {}, 'Seed ' + (h.seed ?? '?')),
    h.version ? el('span', {class: 'chip', title: 'Package version'}, h.version) : null,
    e.partial_line ? el('span', {class: 'chip'}, 'Partial last line skipped') : null,
    e.sources.frames_from === 'local' ? el('span', {class: 'chip', title: e.sources.twin}, 'Full record from the runs folder')
      : e.frames.length <= e.actions.length ? el('span', {class: 'chip'}, `Trimmed copy: ${e.frames.length} of ${e.actions.length + 1} frames`) : null,
    el('span', {class: 'push'}),
    label({label: e.reward.masked ? 'masked' : e.reward.label, reward: e.reward.reward}),
    el('small', {title: 'Stop reason'}, e.end ? e.end.reason : 'open · no end event'))
  const railnav = el('div', {class: 'railnav'}, ['Actions', 'Checks', 'Output', 'Task'].map(t => btn(t, () => { S.tab = t; draw() }, t === S.tab)))
  const scroll = el('div', {class: 'scroll'}, rail())
  const M = e.actions.length
  const stage = el('div', {class: 'stage'},
    el('div', {class: 'head'}, btn('Before', () => { S.before = true; draw() }, S.before, null), btn('After', () => { S.before = false; draw() }, !S.before),
      el('small', {class: 'push'}, `${e.frames.length} frames · ${f.path || 'no image'}`)),
    frame(),
    el('div', {class: 'caption'}, el('b', {}, a ? `Action ${S.n} of ${M} · ${verb(a.name)}` : 'Start · Starting screen'), '   ', args(a),
      a && a.crop ? '   (a zoom: the result is a crop of the screen)' : ''),
    el('div', {class: 'controls'}, btn('←', () => seek(S.n - 1)), btn(S.timer ? 'Pause' : 'Play', toggle, !!S.timer, 'outline'), btn('→', () => seek(S.n + 1)),
      el('input', {type: 'range', 'aria-label': 'Action number', min: 0, max: M, value: S.n, oninput: ev => seek(+ev.target.value)}),
      el('span', {class: 'mono'}, `${S.n} / ${M}`)),
    el('div', {class: 'row'}, btn('‹ Previous frame', () => kept(-1), undefined, 'outline'), btn('Next frame ›', () => kept(1), undefined, 'outline'),
      el('small', {class: 'push'}, e.model || '')))
  $('main').replaceChildren(top, el('div', {class: 'workspace'}, el('aside', {}, railnav, scroll), stage))
  if (focusRange) stage.querySelector('input[type=range]').focus({preventScroll: true})
  const sel = S.tab === 'Actions' ? scroll.querySelector('button[aria-pressed=true]') : scroll.querySelector('[aria-current=true]')
  if (sel) scroll.scrollTop = sel.offsetTop - scroll.clientHeight / 2
  writeHash()
}

document.addEventListener('keydown', e => {
  if (!S.id || !S.ep || $('zoom').open || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) return
  if (e.key === 'ArrowLeft') seek(S.n - 1)
  else if (e.key === 'ArrowRight') seek(S.n + 1)
  else if (e.key === 'Home') seek(0)
  else if (e.key === 'End') seek(S.ep.actions.length)
  else if (e.code === 'Space' && e.target.tagName !== 'BUTTON') toggle()
  else return
  e.preventDefault()
})
window.addEventListener('resize', () => { const b = document.querySelector('.frame'), i = b?.querySelector('img'); if (i && S.before && act(S.n)) mark(b, i, act(S.n)) })
window.addEventListener('hashchange', route)
$('zoom-close').addEventListener('click', () => $('zoom').close())
route()

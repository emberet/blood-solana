import { SERVER, SAVED } from './settings.js'
import { open, ask, check, askWallet, askCoins, wallet, settle, findHolders, askTrail, trail } from './reader.js'
import { watcher } from './live.js'

const $ = id => document.getElementById(id), host = new URL(SERVER).host
const make = (tag, text, cls) => { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e }
const LABELS = { print: 'Print', freeze: 'Freeze', take: 'Take', tax: 'Tax', pause: 'Pause', hook: 'Refuse', rename: 'Rename' }
const POWERS = { print: 'More can be printed', freeze: 'Can be frozen', take: 'Can be taken', tax: 'Can be taxed', pause: 'Can be paused', hook: 'Transfers can be refused', stuck: 'Can’t be sent on' }
const WORDS = { yes: 'Yes', no: 'No', unread: 'Not read' }
let turn = 0
const program = fetch(new URL('coin.wasm', import.meta.url)).then(r => { if (!r.ok) throw new Error(r.status); return r.arrayBuffer() }).then(b => WebAssembly.compile(b)).then(open)
program.catch(() => {})

// a stranger's words: no control or hidden characters, and not too long
const plain = text => [...text.replace(/[\p{C}\p{Zl}\p{Zp}]/gu, '').replace(/\p{M}{3,}/gu, '').trim()].slice(0, 48).join('')
const grouped = n => { const [a, b] = n.split('.'); return a.replace(/\B(?=(\d{3})+$)/g, ',') + (b ? '.' + b : '') }
const ago = time => { const n = Math.max(0, Math.round(Date.now() / 1000 - time)); return n < 120 ? `${n} seconds` : `${Math.round(n / 60)} minutes` }
const link = a => { const e = make('a', a, 'addr'); e.href = `https://explorer.solana.com/address/${a}`; e.rel = 'noopener noreferrer'; e.target = '_blank'; return e }

function vials(facts) {
  $('vials').replaceChildren(...Object.entries(LABELS).map(([key, label]) => {
    const f = facts?.find(x => x.key === key), li = make('li', '', f ? f.answer : 'empty')
    li.append(make('i'), make('span', label)); if (f) li.append(make('b', WORDS[f.answer]))
    return li
  }))
}
function say(text, instead) {
  $('say').replaceChildren(text)
  if (instead) { const b = make('button', 'Check the coin it holds', 'btn'); b.type = 'button'; b.onclick = () => go(instead); $('say').append(b) }
}
const live = watcher($, make, { grouped, link, post: (coin, body) => fetchReply(coin, body) })
function clear() { live.stop(); $('result').hidden = $('wallet').hidden = true; $('vials').hidden = false; vials() }

const whenText = c => { const old = !SAVED && Date.now() / 1000 - c.time > 180; return [SAVED ? `A saved answer from ${new Date(c.time * 1000).toLocaleString()}, slot ${grouped(c.slot)}.` : `Read from ${host} at slot ${grouped(c.slot)}, which was ${ago(c.time)} ago.${old ? ' That is old: the server may be behind, or this device’s clock is wrong.' : ''}`, old ? 'old' : ''] }
const count = (n, one, many) => `${grouped(String(n))} ${n === 1 ? one : many}`

function showWallet(c, w) {
  $('waddress').replaceChildren(link(c.coin))
  $('sol').textContent = `${grouped(c.sol)} SOL`
  $('wcount').textContent = count(w.coins.length + w.left_out, 'kind of coin', 'kinds of coin') + (w.empty ? `, and ${count(w.empty, 'empty account', 'empty accounts')}` : '')
  $('leftout').hidden = !w.left_out
  $('leftout').textContent = `This page shows ${w.coins.length} of them. ${count(w.left_out, 'more is', 'more are')} not shown.`
  $('coins').replaceChildren(...w.coins.map(h => {
    const li = make('li'), text = make('div'), name = plain(h.name) || 'No name found', b = make('button', 'Check', 'btn'), title = make('h3', name), s = plain(h.symbol)
    if (s && s !== name) title.append(' ', make('small', s))
    text.append(title, make('p', h.amount ? `${grouped(h.amount)}${h.single ? ', the only one' : h.share ? `, which is ${h.share} of all there are` : ''}` : 'The server is still working this coin out, so its amount is missing. Try again in a few minutes.'), make('p', h.mint, 'mint'))
    const tags = make('p', '', 'tags')
    if (h.frozen) tags.append(make('b', 'Frozen here now'))
    if (!h.read && h.amount) tags.append(make('span', 'Its rules could not be read')); for (const k of h.powers) if (POWERS[k]) tags.append(make('span', POWERS[k]))
    if (tags.childNodes.length) text.append(tags)
    b.type = 'button'; b.setAttribute('aria-label', `Check ${name}`); b.onclick = () => { location.hash = h.mint; scrollTo(0, 0) }
    li.append(text, b); return li
  }))
  ;[$('wwhen').textContent, $('wwhen').className] = whenText(c)
  $('vials').hidden = true; $('wallet').hidden = false
}

function show(c) {
  const name = plain(c.name), symbol = plain(c.symbol)
  $('name').textContent = name || 'No name found'
  $('symbol').textContent = symbol
  $('coin').replaceChildren(link(c.coin))
  $('supply').textContent = grouped(c.supply)
  $('program').textContent = c.program
  const m = c.maker
  $('maker').textContent = m.detail; if (m.who) $('maker').append(link(m.who))
  $('facts').replaceChildren(...c.facts.map(f => {
    const li = make('li', '', f.answer), text = make('div')
    text.append(make('h3', f.question), make('p', f.detail)); if (f.who) text.append(link(f.who))
    li.append(make('b', WORDS[f.answer]), text)
    return li
  }))
  $('notes').hidden = !c.notes.length
  $('notelist').replaceChildren(...c.notes.map(n => make('li', n)))
  ;[$('when').textContent, $('when').className] = whenText(c)
  vials(c.facts)
  $('result').hidden = false
}

const LETTER = i => String.fromCharCode(65 + i)
const cap = i => make('b', LETTER(i), 'cap')
const day = t => new Date(t * 1000).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const steps = n => n === 1 ? 'directly' : `through ${count(n - 1, 'other wallet', 'other wallets')}`
const listed = parts => parts.flatMap((p, i) => i === 0 ? [p] : [i === parts.length - 1 ? ' and ' : ', ', p])

/** The largest holders and what they have in common. `mine` tells whether this coin is still the one on the page. */
async function showHolders(read, c, mine) {
  $('hbody').hidden = true; $('hsay').textContent = 'Looking up the largest holders…'
  let h; try { h = await findHolders(read, c.coin, b => fetchReply(c.coin, b)) } catch (why) { if (mine()) $('hsay').textContent = typeof why === 'string' ? why : 'This page could not read the answer.'; return }
  if (!mine()) return
  live.name(h.list)
  $('hsay').textContent = ''
  const pools = h.list.filter(x => x.kind === 'program').length, blank = h.list.filter(x => x.kind === 'unread').length
  $('hsum').textContent = `${h.wallets ? `The largest ${count(h.wallets, 'wallet', 'wallets')}${h.together ? ` here ${h.wallets === 1 ? 'holds' : 'hold'} ${h.together} of all coins` : ''}.` : 'None of the largest is a person’s wallet, as far as this page can tell.'}${pools ? ` ${count(pools, 'more is', 'more are')} held by programs, such as trading pools.` : ''}${blank ? ` ${count(blank, 'could', 'could')} not be read.` : ''}`
  const untraced = h.list.filter(x => x.kind === 'wallet' && !x.hops.length).length
  $('ties').replaceChildren(...h.ties.map(t => {
    const li = make('li', '', t.kind), p = make('p')
    if (t.kind === 'sent') { const from = h.list.findIndex(x => x.owner === t.who); p.append('SOL went from ', cap(from), ' to ', ...listed(t.holders.map((n, i) => { const s = make('span'); s.append(cap(n), ` ${steps(t.steps[i])}`); return s })), '.') }
    else p.append(...listed(t.holders.map((n, i) => { const s = make('span'); s.append(cap(n), t.steps[i] > 1 ? ` (${steps(t.steps[i])})` : ''); return s })), ' got SOL from the same wallet:')
    li.append(p); if (t.kind === 'source') li.append(link(t.who))
    if (t.feeds >= 20) li.append(make('p', `That wallet is also the earliest sender on record for ${t.feeds >= 100 ? '100 or more' : t.feeds} wallets. Exchanges and apps look like this, so the link may mean nothing.`, 'hint'))
    return li
  }))
  if (!h.ties.length) $('ties').append(make('li', `No link found among these holders.${untraced ? ` For ${untraced} of the ${count(h.wallets, 'wallet', 'wallets')}, the server has no record of SOL arriving, so it can’t tell.` : ''}`, 'none'))
  $('holders').replaceChildren(...h.list.map((x, i) => {
    const li = make('li'), text = make('div'), share = parseFloat(x.share) || 0, bar = make('i', '', 'bar'), top = make('p', '', 'big')
    bar.style.setProperty('--w', `${Math.min(100, share)}%`)
    top.append(make('strong', x.share || 'share not known'), ` ${grouped(x.amount)}`)
    text.append(top, bar, link(x.owner))
    const tags = make('p', '', 'tags')
    if (x.kind === 'program') tags.append(make('b', x.program || 'a program, not a person'))
    if (x.kind === 'unread') tags.append(make('span', 'what this is could not be read'))
    if (c.maker.who === x.owner) tags.append(make('b', 'named by pump.fun as creator'))
    if (x.frozen) tags.append(make('b', 'frozen'))
    if (x.accounts > 1) tags.append(make('span', `${x.accounts} accounts added up`))
    if (tags.childNodes.length) text.append(tags)
    if (x.kind === 'wallet') text.append(make('p', !x.traced ? 'The server could not say where its SOL came from.' : x.hops.length ? `Earliest SOL on record: about ${grouped(x.hops[0].sol)} on ${day(x.hops[0].time)}, from ${x.hops[0].from.slice(0, 4)}…${x.hops[0].from.slice(-4)}` : 'No SOL on record as arriving since about 29 December.', 'mint'))
    li.append(cap(i), text)
    if (x.kind === 'wallet') { const b = make('button', 'Look', 'btn'); b.type = 'button'; b.setAttribute('aria-label', `Look at wallet ${LETTER(i)}`); b.onclick = () => { location.hash = x.owner; scrollTo(0, 0) }; li.append(b) }
    return li
  }))
  $('hbody').hidden = false
}

async function showTrail(read, address, mine) {
  $('trail').replaceChildren(); $('sent').hidden = true; $('fsay').textContent = 'Looking up where its SOL came from…'
  let t; try { const q = askTrail(read, address); if (q.problem) throw q.problem; t = trail(read, address, await fetchReply(address, q.body)); if (t.problem) throw t.problem } catch (why) { if (mine()) $('fsay').textContent = typeof why === 'string' ? why : 'This page could not read the answer.'; return }
  if (!mine()) return
  $('fsay').textContent = !t.hops.length ? 'The server has no record of SOL arriving at this wallet, so it can’t tell. It may have come before 29 December.' : t.older ? 'This wallet sent SOL before the earliest arrival on record, so it had some already. Its real first SOL is older than this.' : ''
  $('trail').replaceChildren(...t.hops.map((h, i) => {
    const li = make('li'), text = make('div')
    text.append(make('h3', `About ${grouped(h.sol)} SOL`), make('p', `${day(h.time)}, ${i ? 'to the wallet above, from' : 'from'}`), link(h.from))
    if (h.older) text.append(make('p', 'This sender’s own earliest SOL on record came after this, so the next step is not where this money came from.', 'hint'))
    const b = make('button', 'Look', 'btn'); b.type = 'button'; b.setAttribute('aria-label', `Look at sender ${i + 1}`); b.onclick = () => { location.hash = h.from; scrollTo(0, 0) }
    li.append(make('b', String(i + 1), 'cap'), text, b); return li
  }))
  if (t.sent.length) { $('sent').hidden = false; $('sent').textContent = `This wallet is the earliest sender on record for ${t.sent.length >= 100 ? '100 or more' : t.sent.length} other ${t.sent.length === 1 ? 'wallet' : 'wallets'}.` }
}

async function fetchReply(coin, body) {
  const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 15000)
  try {
    if (SAVED) { const r = await fetch(`${SAVED}/${coin}.json`); if (!r.ok) throw 'This preview only has the coins above, and no wallets. The real page asks the server for any coin.'; return new Uint8Array(await r.arrayBuffer()) }
    const r = await fetch(SERVER, { method: 'POST', headers: { 'content-type': 'application/json' }, body, signal: stop.signal, credentials: 'omit', referrerPolicy: 'no-referrer' })
    if (r.status === 429) throw 'The server is getting too many questions. Try again in a minute.'
    if (!r.ok) throw `The server did not answer (${r.status}). Try again in a minute.`
    return new Uint8Array(await r.arrayBuffer())
  } catch (why) { throw typeof why === 'string' ? why : 'The server could not be reached. Try again in a minute.' } finally { clearTimeout(timer) }
}

async function look(text) {
  const mine = ++turn
  clear(); say('Checking…'); $('form').setAttribute('aria-busy', 'true')
  try {
    let read; try { read = await program } catch { throw 'A part of this page did not load. Reload it.' }
    const q = ask(read, text); if (q.problem) throw q.problem
    const reply = await settle(b => fetchReply(q.coin, b), q.body, q.coin)
    if (mine !== turn) return
    const c = check(read, q.coin, reply)
    if (c.wallet) {
      const q2 = askWallet(read, c.coin); if (q2.problem) throw q2.problem
      say('Reading what this wallet holds…')
      const held = await settle(b => fetchReply(c.coin, b), q2.body); if (mine !== turn) return
      const q3 = askCoins(read, c.coin, held); if (q3.problem) throw q3.problem
      const coins = q3.body ? await settle(b => fetchReply(c.coin, b), q3.body) : new Uint8Array(); if (mine !== turn) return
      const w = wallet(read, c.coin, held, coins); if (w.problem) throw w.problem
      if (c.wallet === 'yes' || w.coins.length || w.empty) {
        if (location.hash.slice(1) !== c.coin) history.replaceState(null, '', '#' + c.coin)
        showWallet(c, w); say(''); $('from').hidden = !!SAVED; if (!SAVED) void showTrail(read, c.coin, () => mine === turn); $('wallet').focus({ preventScroll: true }); $('wallet').scrollIntoView({ block: 'nearest' }); return
      }
    }
    if (c.problem) { say(c.problem + (c.time ? ` What it knows is ${ago(c.time)} old.` : ''), c.instead); return }
    if (location.hash.slice(1) !== q.coin) history.replaceState(null, '', '#' + q.coin)
    show(c); say(''); $('live').hidden = $('holding').hidden = !!SAVED; if (!SAVED) { live.ready(read, c); void showHolders(read, c, () => mine === turn) } $('result').focus({ preventScroll: true }); $('result').scrollIntoView({ block: 'nearest' })
  } catch (why) { if (mine === turn) say(typeof why === 'string' ? why : 'This page could not read the answer.') } finally { if (mine === turn) $('form').removeAttribute('aria-busy') }
}
function go(text) { $('paste').value = text; look(text) }

$('form').addEventListener('submit', e => { e.preventDefault(); const t = $('paste').value.trim(); if (t) look(t); else { say('Paste a coin or a wallet first.'); $('paste').focus() } })
for (const b of document.querySelectorAll('[data-coin]')) b.addEventListener('click', () => go(b.dataset.coin))
const fromLink = () => { const t = location.hash.slice(1); if (/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(t)) go(t) }
addEventListener('hashchange', fromLink)
$('host').textContent = host; $('preview').hidden = !SAVED
vials(); fromLink()

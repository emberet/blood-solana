import { SERVER, SAVED } from './settings.js'
import { open, ask, check, askWallet, askCoins, wallet, settle } from './reader.js'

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
function clear() { $('result').hidden = $('wallet').hidden = true; $('vials').hidden = false; vials() }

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
        showWallet(c, w); say(''); $('wallet').focus({ preventScroll: true }); $('wallet').scrollIntoView({ block: 'nearest' }); return
      }
    }
    if (c.problem) { say(c.problem + (c.time ? ` What it knows is ${ago(c.time)} old.` : ''), c.instead); return }
    if (location.hash.slice(1) !== q.coin) history.replaceState(null, '', '#' + q.coin)
    show(c); say(''); $('result').focus({ preventScroll: true }); $('result').scrollIntoView({ block: 'nearest' })
  } catch (why) { if (mine === turn) say(typeof why === 'string' ? why : 'This page could not read the answer.') } finally { if (mine === turn) $('form').removeAttribute('aria-busy') }
}
function go(text) { $('paste').value = text; look(text) }

$('form').addEventListener('submit', e => { e.preventDefault(); const t = $('paste').value.trim(); if (t) look(t); else { say('Paste a coin or a wallet first.'); $('paste').focus() } })
for (const b of document.querySelectorAll('[data-coin]')) b.addEventListener('click', () => go(b.dataset.coin))
const fromLink = () => { const t = location.hash.slice(1); if (/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(t)) go(t) }
addEventListener('hashchange', fromLink)
$('host').textContent = host; $('preview').hidden = !SAVED
vials(); fromLink()

// Watches a coin. The server works out all accounts about once a minute or two, and then sends every one that changed
// since the last time, in one batch with one slot. The Blood program reads each message.
import { STREAM } from './settings.js'
import { askLive, change, findBefore } from './reader.js'

const ROWS = 60, MINUTES = 10, MOST = 4000

export function watcher($, make, { grouped, link, post }) {
  let read = null, coin = null, socket = null, wanted = false, tries = 0, began = 0, came = 0, ends = 0, retry = 0, tick = 0, seen = new Map(), names = new Map(), queue = [], since = null, asking = false, batches = new Set(), total = 0, skipped = 0, opened = 0
  const state = text => { $('lstate').textContent = text }
  const button = () => { $('watch').textContent = wanted ? 'Stop' : 'Watch' }

  function close() { const s = socket; socket = null; if (s) { s.onopen = s.onmessage = s.onclose = s.onerror = null; s.close() } }
  function stop(why = '') { wanted = false; clearTimeout(retry); clearInterval(tick); close(); queue = []; button(); state(why) }

  function connect() {
    // what changed while nobody listened is not known, so nothing is compared across a break
    seen = new Map(); queue = []; since = null; asking = true; batches = new Set()
    const s = socket = new WebSocket(STREAM), q = askLive(read, coin.coin, coin.program)
    s.onopen = () => s.send(q.body)
    s.onmessage = e => {
      if (e.data.startsWith('{"jsonrpc":"2.0","method"') || e.data.includes('"params"')) { total++; came = Date.now(); if (queue.length < MOST) queue.push(e.data); else skipped++; return }
      let r; try { r = JSON.parse(e.data) } catch { return }
      if (r.error) { stop('The server refused to send changes. Try again in a minute.'); return }
      tries = 0; opened = Date.now()
      // asked only after the stream has begun, so that no batch falls between the two
      findBefore(read, coin.coin, b => post(coin.coin, b)).then(b => { if (socket === s && b.slot) since = { slot: Number(b.slot), held: new Map(b.held.map(h => [h.account, h.units])) } }, () => {}).finally(() => { if (socket === s) asking = false })
    }
    s.onclose = s.onerror = () => {
      if (socket !== s) return
      close(); opened = 0
      if (!wanted) return
      if (++tries > 5) { stop('The connection was lost. Try again in a minute.'); return }
      state('The connection was lost. Trying again…'); retry = setTimeout(connect, 1000 * 2 ** tries)
    }
  }

  function row(c) {
    const li = make('li', '', c.way || 'now'), text = make('div'), who = names.get(c.owner)
    text.append(make('strong', c.way ? `${c.way === 'more' ? '+' : '−'}${grouped(c.by)}` : c.units === '0' ? 'now holds none' : `now holds ${grouped(c.amount)}`))
    if (c.way) text.append(make('span', ` now ${c.units === '0' ? 'none' : grouped(c.amount)}`))
    const p = make('p'); if (who) p.append(make('b', who.letter, 'cap'), who.program ? ` ${who.program} ` : ' '); p.append(link(c.owner)); text.append(p)
    li.append(text, make('time', new Date().toLocaleTimeString()))
    return li
  }
  function draw() {
    if (!wanted) return
    if (Date.now() > ends) { stop(`Stopped after ${MINUTES} minutes, to save the server work.`); return }
    // a batch takes some seconds to come in, and is drawn as one, with the largest holders on top
    if (asking || (queue.length && Date.now() - came < 900)) return
    const news = []
    for (const m of queue) {
      const bytes = new TextEncoder().encode(m)
      let c; try {
        c = change(read, coin.coin, coin.decimals, '', bytes); if (!c.read) continue
        const before = seen.get(c.account) ?? (since && Number(c.slot) > since.slot ? since.held.get(c.account) : undefined)
        if (before !== undefined) c = change(read, coin.coin, coin.decimals, before, bytes)
      } catch { continue }
      batches.add(c.slot); seen.set(c.account, c.units)
      if (c.way !== 'same') news.push(c)
    }
    queue = []
    // in each batch: the largest holders, then where the difference is known, then who has the most
    const rank = c => (names.has(c.owner) ? 0 : c.way ? 1 : 2), size = c => BigInt(c.units)
    news.sort((a, b) => rank(a) - rank(b) || (size(b) > size(a) ? 1 : size(b) < size(a) ? -1 : 0))
    if (news.length > ROWS) skipped += news.length - ROWS
    if (news.length) { $('feed').prepend(...news.slice(0, ROWS).map(row)); while ($('feed').children.length > ROWS * 3) $('feed').lastChild.remove(); $('feed').scrollTop = 0 }
    const waited = Math.max(1, Math.round((Date.now() - began) / 1000))
    if (opened) state(batches.size ? `Live. ${grouped(String(total))} ${total === 1 ? 'change' : 'changes'} in ${batches.size} ${batches.size === 1 ? 'batch' : 'batches'}.${skipped ? ` ${grouped(String(skipped))} smaller ones are not listed.` : ''} The next batch comes by itself.` : `Connected, and waiting for the next batch: ${waited} seconds so far. It can take two minutes, and a quiet coin takes longer.`)
  }
  function start() {
    stop(); wanted = true; tries = total = skipped = opened = 0; began = Date.now(); ends = began + MINUTES * 60000
    $('feed').replaceChildren(); button(); state('Connecting…'); connect(); tick = setInterval(draw, 500)
  }
  $('watch').addEventListener('click', () => wanted ? stop('Stopped.') : start())
  addEventListener('pagehide', () => stop())
  document.addEventListener('visibilitychange', () => { if (document.hidden && wanted) stop('Stopped, because this page was out of sight.') })
  return {
    stop() { stop(); $('feed').replaceChildren() },
    ready(r, c) { read = r; coin = c; names = new Map() },
    name(list) { names = new Map(list.map((x, i) => [x.owner, { letter: String.fromCharCode(65 + i), program: x.program }])) }
  }
}

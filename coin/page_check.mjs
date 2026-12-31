// Opens the page in a browser and checks coins on the real server. Needs Playwright and coin/build.sh.
import fs from 'node:fs'
import { createServer } from 'node:http'
import { createRequire } from 'node:module'
import { SERVER } from './page/settings.js'
const { chromium } = createRequire(import.meta.url)('playwright')
const root = new URL('page/', import.meta.url), shots = process.argv[2]
const csp = fs.readFileSync(new URL('_headers', root), 'utf8').match(/Content-Security-Policy: (.*)/)[1]
const TYPES = { html: 'text/html; charset=utf-8', js: 'text/javascript', css: 'text/css', wasm: 'application/wasm', woff2: 'font/woff2' }
const server = createServer((q, a) => {
  const path = q.url === '/' ? 'index.html' : q.url.slice(1).split('?')[0], file = new URL(path, root)
  if (path.includes('..') || !fs.existsSync(file)) return a.writeHead(404).end()
  a.writeHead(200, { 'content-type': TYPES[path.split('.').pop()] ?? 'text/plain', 'content-security-policy': csp }).end(fs.readFileSync(file))
}).listen(0, '127.0.0.1')
await new Promise(r => server.once('listening', r))
const url = `http://127.0.0.1:${server.address().port}/`, browser = await chromium.launch()
let bad = 0; const say = (ok, t) => { console.log(ok ? 'ok  ' : 'FAIL', t); if (!ok) bad++ }
const visit = async (o = {}) => { const p = await (await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2, ...o })).newPage(); p.errors = []; p.on('pageerror', e => p.errors.push(e.message)); p.on('console', m => m.type() === 'error' && p.errors.push(m.text())); return p }
const look = async (p, text) => { await p.fill('#paste', text); await p.click('.full'); await p.waitForFunction(() => !document.getElementById('form').hasAttribute('aria-busy')) }
const ANSWERS = p => p.$$eval('#facts > li > b', l => l.map(b => b.textContent).join(' '))

const p = await visit(); await p.goto(url)
if (shots) await p.screenshot({ path: `${shots}/start.png` })
await p.click('text=PYUSD'); await p.waitForSelector('#result:not([hidden])', { timeout: 20000 })
say(await ANSWERS(p) === 'Yes Yes Yes Yes No Yes Yes', 'PYUSD, live: ' + await ANSWERS(p))
say((await p.textContent('#when')).includes('Read from'), await p.textContent('#when'))
say(p.url().endsWith('#2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo'), 'the address bar has a link to this coin')
if (shots) await p.screenshot({ path: `${shots}/pyusd.png`, fullPage: true })
await look(p, 'https://pump.fun/coin/HaqXzCfeyUma4QZdXdGoWNGvW73jY7R47nvotJ3Epump')
say(await ANSWERS(p) === 'No No No No No No No' && (await p.textContent('#maker')).includes('3DkBsUje'), 'blood-solana from a pump.fun link, live')
await p.waitForSelector('#hbody:not([hidden])', { timeout: 20000 }); say((await p.$$('#holders > li')).length > 10 && (await p.textContent('#holders > li')).includes('PumpSwap'), 'its holders, live: ' + await p.textContent('#hsum'))
await p.click('#watch'); await p.waitForFunction(() => document.getElementById('lstate').textContent.match(/^(Live|Connected)/), null, { timeout: 20000 }); await p.click('#watch'); say(await p.textContent('#lstate') === 'Stopped.', 'watching starts and stops')
await look(p, 'hello'); say(await p.isHidden('#result') && (await p.textContent('#say')).includes('no Solana address'), 'a word is refused, and the last coin is gone')
await look(p, 'BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG'); say(await p.isHidden('#result'), 'not a coin: ' + await p.textContent('#say'))
// wallets: one that has not traded for long, and a coin's page from it and back
const W = 'EXyRocWQQMWXrHFgeaH9pwAsUZQDvPz4m8qJFbmmJYiu'
await look(p, W); await p.waitForFunction(() => !document.getElementById('fsay').textContent.startsWith('Looking'), null, { timeout: 20000 }); say(true, 'where its SOL came from: ' + (await p.textContent('#fsay') || await p.textContent('#trail'))); const n = await p.$$eval('#coins > li', l => l.length)
say(await p.isVisible('#wallet') && await p.isHidden('#result') && n > 0 && (await p.textContent('#sol')).endsWith(' SOL'), `a wallet, live: ${await p.textContent('#sol')}, ${await p.textContent('#wcount')}`)
if (shots) await p.screenshot({ path: `${shots}/wallet.png`, fullPage: true })
await p.click('#coins button'); await p.waitForSelector('#result:not([hidden])', { timeout: 20000 })
say(await p.isHidden('#wallet'), 'a coin in it opens its check: ' + await p.textContent('#name'))
await p.goBack(); await p.waitForSelector('#wallet:not([hidden])', { timeout: 20000 }); say(p.url().endsWith(W), 'Back returns to the wallet')
await look(p, 'US517G5965aydkZ46HS38QLi7UQiSojurfbQfKCELFx'); say(await p.isHidden('#wallet') && (await p.textContent('#say')).includes('no coin or wallet'), 'an unused address: ' + await p.textContent('#say'))
await look(p, '5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1'); say(await p.isHidden('#wallet') && (await p.textContent('#say')).includes('too many'), 'a huge wallet: ' + await p.textContent('#say'))
say(p.errors.length === 0, 'no errors ' + p.errors)

// a stranger's words, and servers that fail
const usdc = JSON.parse(fs.readFileSync(new URL('../testdata/coin/mine.json', import.meta.url)))
const evil = '<img src=x>', data = Buffer.from(usdc.result.value[0].data[0], 'base64'); data.write(evil + '\u202e'.slice(0, 0), data.indexOf('blood-solana')); usdc.result.value[0].data[0] = data.toString('base64')
await p.clock.setFixedTime(new Date('2027-01-01'))
await p.route(SERVER, r => r.fulfill({ json: usdc, headers: { 'access-control-allow-origin': '*' } })); await look(p, 'HaqXzCfeyUma4QZdXdGoWNGvW73jY7R47nvotJ3Epump')
say((await p.textContent('#name')).startsWith('<img') && await p.$$eval('#result img', l => l.length) === 0, 'markup in a name stays text'); say(await p.getAttribute('#when', 'class') === 'old', 'an old answer is marked')
// a server that can't give one account now, as the node does: the made-up wallet's PYUSD must be shown as not read
const saved = n => JSON.parse(fs.readFileSync(new URL(`../testdata/coin/${n}.json`, import.meta.url))), PY = '2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo', CORS = { 'access-control-allow-origin': '*' }
const clock = saved('usdc').result.value[3], sol = { data: ['', 'base64'], lamports: 1500000000, owner: '11111111111111111111111111111111', executable: false }
const known = new Map()
await p.unroute(SERVER); await p.route(SERVER, r => {
  const b = r.request().postDataJSON(); if (Array.isArray(b) && b.length === 3) return r.fulfill({ json: saved('held'), headers: CORS })
  if (!Array.isArray(b)) return r.fulfill({ json: { jsonrpc: '2.0', id: b.id, result: { context: { slot: 5 }, value: [sol, null, null, clock] } }, headers: CORS })
  const keys = b[0].params[0], all = saved('held_coins')[0].result.value; keys.forEach((k, i) => known.has(k) || known.set(k, all[i]))
  return r.fulfill({ json: [keys.includes(PY) ? { jsonrpc: '2.0', id: b[0].id, error: { code: -32016, message: 'stale', data: { staleAccounts: [PY] } } } : { jsonrpc: '2.0', id: b[0].id, result: { context: { slot: 5 }, value: keys.map(k => k.startsWith('Sysvar') ? clock : known.get(k)) } }], headers: CORS })
})
await look(p, 'US517G5965aydkZ46HS38QLi7UQiSojurfbQfKCELFx'); const rows = await p.$$eval('#coins > li', l => l.map(x => x.textContent))
say(rows.length === 3 && rows.filter(x => x.includes('still working')).length === 1 && rows.find(x => x.includes(PY)).includes('still working'), 'one coin that the server can’t give is told, and the others are shown')
for (const [what, f] of [['429', r => r.fulfill({ status: 429, headers: { 'access-control-allow-origin': '*' } })], ['down', r => r.abort()], ['nonsense', r => r.fulfill({ body: '<html>', headers: { 'access-control-allow-origin': '*' } })]]) {
  await p.unroute(SERVER); await p.route(SERVER, f); await look(p, 'HaqXzCfeyUma4QZdXdGoWNGvW73jY7R47nvotJ3Epump'); say(await p.isHidden('#result') && !!(await p.textContent('#say')), `${what}: ${await p.textContent('#say')}`)
}
const m = await visit({ viewport: { width: 360, height: 740 } }); await m.goto(url + '#Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh'); await m.waitForSelector('#result:not([hidden])', { timeout: 20000 })
say(await m.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'a link opens its coin, and a small phone needs no sideways scroll')
if (shots) await m.screenshot({ path: `${shots}/phone.png`, fullPage: true })
await look(m, W); say(await m.isVisible('#wallet') && await m.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'nor does a wallet')
if (shots) await m.screenshot({ path: `${shots}/phone-wallet.png`, fullPage: true })
await browser.close(); server.close(); process.exit(bad ? 1 : 0)

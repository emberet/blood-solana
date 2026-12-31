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
await look(p, 'hello'); say(await p.isHidden('#result') && (await p.textContent('#say')).includes('no Solana address'), 'a word is refused, and the last coin is gone')
await look(p, 'BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG'); say(await p.isHidden('#result'), 'not a coin: ' + await p.textContent('#say'))
say(p.errors.length === 0, 'no errors ' + p.errors)

// a stranger's words, and servers that fail
const usdc = JSON.parse(fs.readFileSync(new URL('../testdata/coin/mine.json', import.meta.url)))
const evil = '<img src=x>', data = Buffer.from(usdc.result.value[0].data[0], 'base64'); data.write(evil + '\u202e'.slice(0, 0), data.indexOf('blood-solana')); usdc.result.value[0].data[0] = data.toString('base64')
await p.clock.setFixedTime(new Date('2027-01-01'))
await p.route(SERVER, r => r.fulfill({ json: usdc, headers: { 'access-control-allow-origin': '*' } })); await look(p, 'HaqXzCfeyUma4QZdXdGoWNGvW73jY7R47nvotJ3Epump')
say((await p.textContent('#name')).startsWith('<img') && await p.$$eval('#result img', l => l.length) === 0, 'markup in a name stays text'); say(await p.getAttribute('#when', 'class') === 'old', 'an old answer is marked')
for (const [what, f] of [['429', r => r.fulfill({ status: 429, headers: { 'access-control-allow-origin': '*' } })], ['down', r => r.abort()], ['nonsense', r => r.fulfill({ body: '<html>', headers: { 'access-control-allow-origin': '*' } })]]) {
  await p.unroute(SERVER); await p.route(SERVER, f); await look(p, 'HaqXzCfeyUma4QZdXdGoWNGvW73jY7R47nvotJ3Epump'); say(await p.isHidden('#result') && !!(await p.textContent('#say')), `${what}: ${await p.textContent('#say')}`)
}
const m = await visit({ viewport: { width: 360, height: 740 } }); await m.goto(url + '#Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh'); await m.waitForSelector('#result:not([hidden])', { timeout: 20000 })
say(await m.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'a link opens its coin, and a small phone needs no sideways scroll')
if (shots) await m.screenshot({ path: `${shots}/phone.png`, fullPage: true })
await browser.close(); server.close(); process.exit(bad ? 1 : 0)

// Compares the page's largest holders with Solana's own server.
//
//     sh coin/build.sh && node coin/compare_holders.mjs COIN...
//
// That server refuses `getTokenLargestAccounts`, so it is asked for what each account holds, and where it allows, for
// every account of the coin, which also shows whether a larger holder is missing. What traded in between differs. Uses curl.
import fs from 'node:fs'
import { execFileSync } from 'node:child_process'
import { open, askAccounts, findHolders } from './page/reader.js'
const read = open(new WebAssembly.Module(fs.readFileSync(new URL('page/coin.wasm', import.meta.url)))), N = 'https://node.bloodclient.app/state/rpc', M = 'https://api.mainnet-beta.solana.com'
const post = u => async b => { for (let k = 0; k < 3; k++) { try { const t = execFileSync('curl', ['-s', '-m', '20', u, '-H', 'content-type: application/json', '--data-binary', '@-'], { input: b, maxBuffer: 1e9 }); if (!t.includes('"code": 429') && !t.includes('"code":429')) return new Uint8Array(t) } catch { /* again */ } execFileSync('sleep', ['3']) } throw 'no answer' }
const text = b => JSON.parse(new TextDecoder().decode(b))
const A = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz', hex = s => { let n = 0n; for (const c of s) n = n * 58n + BigInt(A.indexOf(c)); return n.toString(16).padStart(64, '0') }
const sum = datas => { const m = new Map(); for (const x of datas) if (x) { const d = Buffer.from(x[0], 'base64'), o = d.subarray(32, 64).toString('hex'); m.set(o, (m.get(o) ?? 0n) + d.readBigUInt64LE(64)) } return m }
let bad = 0
for (const coin of process.argv.slice(2)) try {
  let found; const keep = async b => { const r = await post(N)(b); found ??= r; return r }
  const h = await findHolders(read, coin, keep)
  const theirs = text(await post(M)(askAccounts(read, coin, found).body)).result.value, want = sum(theirs.slice(0, -1).map(a => a?.data))
  const same = h.list.filter(x => want.get(hex(x.owner)) === BigInt(x.units)).length
  let whole = 'it does not list every account'
  const all = text(await post(M)(JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'getProgramAccounts', params: [theirs.at(-1).owner, { encoding: 'base64', dataSlice: { offset: 0, length: 165 }, filters: [{ memcmp: { offset: 0, bytes: coin } }] }] }))).result
  if (all) { const every = [...sum(all.map(a => a.account.data))].sort((a, b) => (b[1] > a[1] ? 1 : -1)), top = every.slice(0, h.list.length), missing = top.filter(([o]) => !h.list.some(x => hex(x.owner) === o)); whole = `of all ${all.length} accounts, ${missing.length} of the largest are missing here` }
  console.log(same === h.list.length ? 'ok  ' : 'DIFF', coin, `${same} of ${h.list.length} holders have the same amount; ${whole}`); if (same !== h.list.length) bad++
} catch (why) { console.log('SKIP', coin, why) }
console.log(bad, 'coins differ')

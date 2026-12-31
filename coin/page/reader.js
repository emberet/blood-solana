// Calls the Blood program. One that has stopped is thrown away and never used again.
export function open(module) {
  let x = null
  return question => {
    if (!x) { x = new WebAssembly.Instance(module, {}).exports; x.__wasm_call_ctors?.() }
    try {
      const p = x.blood_alloc(question.length, 16) >>> 0
      new Uint8Array(x.memory.buffer).set(question, p)
      let room = 1 << 15, out = x.blood_alloc(room, 16) >>> 0
      let n = x.coin_answer(p, question.length, out, room) >>> 0
      if (n > room) { x.blood_free(out, room); room = n; out = x.blood_alloc(room, 16) >>> 0; n = x.coin_answer(p, question.length, out, room) >>> 0 }
      const text = new TextDecoder().decode(new Uint8Array(x.memory.buffer, out, n))
      x.blood_free(p, question.length); x.blood_free(out, room)
      return JSON.parse(text)
    } catch (why) { x = null; throw why }
  }
}
const bytes = text => new TextEncoder().encode(text)
export const ask = (read, text) => read(bytes('A' + text))
const join = (...parts) => { const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let at = 0; for (const p of parts) { all.set(p, at); at += p.length } return all }
export const check = (read, coin, reply) => read(join(bytes(`C${coin}\n`), reply))
export const askWallet = (read, address) => read(bytes('W' + address))
export const askCoins = (read, address, held) => read(join(bytes(`H${address}\n`), held))
export const wallet = (read, address, held, coins) => read(join(bytes(`L${address}\n${held.length}\n`), held, coins))

// The node refuses a whole question while it is still working out one account in it (code -32016), and names that
// account. So ask again with the clock's account in its place, which the Blood program knows as "not read now".
// `needed` is an account that nothing can stand in for.
const CLOCK = 'SysvarC1ock11111111111111111111111111111111'
export async function settle(post, body, needed) {
  const text = b => JSON.parse(new TextDecoder().decode(b))
  const first = await post(body)
  let all; try { all = text(first) } catch { return first }
  const asked = JSON.parse(body), many = Array.isArray(asked), questions = [].concat(asked), answers = new Map([].concat(all).map(a => [a?.id, a]))
  let changed = false
  for (let round = 0; round < 4; round++) {
    const again = []
    for (const q of questions) {
      const e = answers.get(q.id)?.error, stale = e?.code === -32016 && Array.isArray(e.data?.staleAccounts) ? e.data.staleAccounts : []
      if (q.method !== 'getMultipleAccounts' || !stale.length || stale.includes(needed)) continue
      const keys = q.params[0].map(k => stale.includes(k) ? CLOCK : k)
      if (keys.some((k, i) => k !== q.params[0][i])) { q.params[0] = keys; again.push(q) }
    }
    if (!again.length) break
    let next; try { next = text(await post(JSON.stringify(many ? again : again[0]))) } catch (why) { if (typeof why === 'string') throw why; break }
    for (const a of [].concat(next)) if (a) { answers.set(a.id, a); changed = true }
  }
  return changed ? bytes(JSON.stringify(many ? [...answers.values()] : [...answers.values()][0])) : first
}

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
export function check(read, coin, reply) {
  const head = bytes(`C${coin}\n`), all = new Uint8Array(head.length + reply.length)
  all.set(head); all.set(reply, head.length)
  return read(all)
}

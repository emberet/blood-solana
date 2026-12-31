// Reads lines of `{"coin", "reply"}` and prints what the page would get for each. For coin/compare.py.
import fs from 'node:fs'
import { open, ask, check } from './page/reader.js'
const read = open(new WebAssembly.Module(fs.readFileSync(new URL('page/coin.wasm', import.meta.url))))
for (const line of fs.readFileSync(0, 'utf8').split('\n')) if (line) {
  const { coin, reply } = JSON.parse(line)
  console.log(JSON.stringify({ ask: ask(read, coin), check: check(read, coin, new TextEncoder().encode(JSON.stringify(reply))) }))
}

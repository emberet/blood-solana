// The JavaScript side of the benchmark. See ../README.md for what each operation is.
import { readFileSync } from 'node:fs'
import bs58 from 'bs58'
import { PublicKey, VersionedTransaction, TransactionMessage, TransactionInstruction } from '@solana/web3.js'
import * as kit from '@solana/kit'

const [dir, mode] = process.argv.slice(2), read = f => new Uint8Array(readFileSync(`${dir}/${f}`))
const split = (b, n) => Array.from({ length: b.length / n }, (_, i) => b.slice(i * n, i * n + n))
const keys = split(read('keys.bin'), 32), sigs = split(read('sigs.bin'), 64), raw = read('txs.bin'), txs = []
for (let p = 0; p < raw.length;) { const n = new DataView(raw.buffer).getUint32(p, true); txs.push(raw.slice(p + 4, p + 4 + n)); p += 4 + n }
const kt = keys.map(k => bs58.encode(k)), st = sigs.map(k => bs58.encode(k)), enc = new TextEncoder()
let sink = 0
function run(op, lib, n, f, bytes) {
  if (mode === 'hash') {
    let h = 0xcbf29ce484222325n
    for (let i = 0; i < n; i++) for (const b of bytes(f(i))) h = ((h ^ BigInt(b)) * 0x100000001b3n) & 0xffffffffffffffffn
    return console.log(op, lib, h.toString(16).padStart(16, '0'))
  }
  const use = r => { sink += typeof r === 'boolean' ? +r : (r.length ?? 1) }
  const pass = reps => { const t = process.hrtime.bigint(); for (let r = 0; r < reps; r++) for (let i = 0; i < n; i++) use(f(i)); return Number(process.hrtime.bigint() - t) }
  pass(1); const reps = Math.max(1, Math.ceil(2e7 / pass(1)))
  pass(reps) // let the engine optimise before anything counts
  for (let r = 0; r < +mode; r++) console.log(op, lib, (pass(Math.max(1, reps >> 2)) / (Math.max(1, reps >> 2) * n)).toFixed(3))
}
const text = s => enc.encode(s), same = b => b
const addressCodec = kit.getAddressCodec()
run('string32', 'js-bs58', keys.length, i => bs58.encode(keys[i]), text)
run('string32', 'js-kit', keys.length, i => addressCodec.decode(keys[i]), text)
run('decode32', 'js-bs58', keys.length, i => bs58.decode(kt[i]), same)
run('decode32', 'js-kit', keys.length, i => addressCodec.encode(kt[i]), same)
run('decode64', 'js-bs58', sigs.length, i => bs58.decode(st[i]), same)
run('on_curve', 'js-web3', keys.length, i => PublicKey.isOnCurve(keys[i]), b => [+b])
const pk = keys.map(k => new PublicKey(k)), token = new PublicKey('TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA'), ata = new PublicKey('ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL')
run('find_ata', 'js-web3', keys.length, i => PublicKey.findProgramAddressSync([keys[i], token.toBytes(), keys[(i + 1) % keys.length]], ata), ([k, b]) => [...k.toBytes(), b])
const kitTx = kit.getTransactionDecoder(), old = txs.filter(t => t[0] !== 0x81)
if (mode !== 'hash') {
  run('tx_parse', 'js-kit', txs.length, i => kitTx.decode(txs[i]))
}

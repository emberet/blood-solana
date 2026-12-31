// Compares what the page says about real wallets with how Solana's own server parses the same accounts.
//
//     sh coin/build.sh && node coin/compare_wallets.mjs WALLET...
//
// A wallet that trades between the two answers differs, so ask again for one that does. Uses curl.
import fs from 'node:fs'
import { open, ask, check, askWallet, askCoins, wallet, settle } from './page/reader.js'
const read=open(new WebAssembly.Module(fs.readFileSync(new URL('page/coin.wasm', import.meta.url)))), N='https://node.bloodclient.app/state/rpc', M='https://api.mainnet-beta.solana.com'
import { execFileSync } from 'node:child_process'
const post=(u,b)=>{for(let k=0;k<5;k++){const f='/tmp/b'+process.pid;fs.writeFileSync(f,b);try{return new Uint8Array(execFileSync('curl',['-sf','--compressed','-m','30',u,'-H','content-type: application/json','--data-binary','@'+f],{maxBuffer:1e9}))}catch(e){execFileSync('sleep',['4'])}}throw u}
const P=['TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA','TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb']
let bad=0
for(const w of process.argv.slice(2)){
  const c=check(read,w,await settle(async b=>post(N,b),ask(read,w).body,w)); if(!c.wallet){console.log(w,'not a wallet:',c.problem);continue}
  const t=Date.now(),h=await settle(async b=>post(N,b),askWallet(read,w).body),q=askCoins(read,w,h); if(q.problem){console.log(w,q.problem);continue}
  const r=wallet(read,w,h,q.body?await settle(async b=>post(N,b),q.body):new Uint8Array()); const ms=Date.now()-t
  const want=new Map();let empty=0
  for(const p of P)for(const x of JSON.parse(Buffer.from(post(M,JSON.stringify({jsonrpc:'2.0',id:1,method:'getTokenAccountsByOwner',params:[w,{programId:p},{encoding:'jsonParsed',commitment:'finalized'}]})))).result.value){const i=x.account.data.parsed.info,n=BigInt(i.tokenAmount.amount);if(!n){empty++;continue}const o=want.get(i.mint)??[0n,i.tokenAmount.decimals,false];want.set(i.mint,[o[0]+n,o[1],o[2]||i.state==='frozen'])}
  const units=(s,d)=>{const[a,b='']=s.split('.');return BigInt(a+b.padEnd(d,'0'))}
  const diff=r.coins.filter(x=>x.read).filter(x=>{const v=want.get(x.mint);return!v||units(x.amount,v[1])!==v[0]||v[2]!==x.frozen}).length
  const lam=JSON.parse(Buffer.from(post(M,JSON.stringify({jsonrpc:'2.0',id:1,method:'getBalance',params:[w,{commitment:'finalized'}]})))).result.value
  const ok=!r.problem&&diff===0&&r.coins.length+r.left_out===want.size&&r.empty===empty&&units(c.sol,9)===BigInt(lam); bad+=!ok
  console.log(ok?'ok  ':'DIFF',w,r.problem,'sol',c.sol,lam,'coins',r.coins.length,'+',r.left_out,'of',want.size,'empty',r.empty,empty,'differ',diff,ms+'ms','frozen',r.coins.filter(x=>x.frozen).length,'unnamed',r.coins.filter(x=>!x.name).length,'unread',r.coins.filter(x=>!x.read).length)
}
console.log(bad, 'wallets differ'); process.exit(bad ? 1 : 0)

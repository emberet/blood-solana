# Security

This library is **experimental and unaudited**, and so are Blood's compiler and its TLS. Don't let money depend on it alone.

## What it never does

It never asks for, holds or stores a private key or recovery words, and it never signs or sends a transaction. Code that does is not part of this project.

## What it trusts

- **The server you choose.** A server, or somebody who can change its replies, can show a false balance, trade or blockhash. Replies that do not fit together are refused, but a false one that fits is not noticed.
- **Names and symbols of tokens are whatever a stranger typed.** They can copy another token's.

An address in `SOLANA_RPC_URL` can hold a key. The library's error texts leave it out. Keep it out of files you share.

## Report a problem

Please don't open a public issue for something that could cost people money. Use [a private report](https://github.com/emberet/blood-solana/security/advisories/new) on GitHub. If that page is not available, open an issue that says only that you have found something, without the details.

Useful to know: the version, what you ran, and the signature or the saved reply that shows it. Never send a private key.

Only the newest version gets fixes.

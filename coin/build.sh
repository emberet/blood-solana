#!/bin/sh
# Builds page/coin.wasm. Needs Blood and wasm-ld. Then serve page/ from any static host.
set -e
cd "$(dirname "$0")/.."
blood build coin.coin_answer --cdylib --target wasm32-unknown-unknown --release -o coin/page/coin.wasm

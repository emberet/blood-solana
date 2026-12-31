// The one server that the page asks. To use another, change it here and in `connect-src` in _headers.
// It has to answer browsers from any site (CORS), and everyone can read this address, so never put a key in it.
export const SERVER = 'https://node.bloodclient.app/state/rpc'
// Its stream, for watching a coin.
export const STREAM = 'wss://node.bloodclient.app/ws'
// Only for a preview that can't reach the server: a folder with saved replies, named by coin.
export const SAVED = ''

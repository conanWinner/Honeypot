// CI "build" for the demo web container: the image is plain nginx, so check its config instead.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const conf = readFileSync(new URL('../nginx.conf', import.meta.url), 'utf8')
const docker = readFileSync(new URL('../Dockerfile', import.meta.url), 'utf8')
assert.match(conf, /location \/api\/ \{[^}]*proxy_pass http:\/\/honeypot-api:8000;/s, '/api must proxy to the API')
assert.match(conf, /location = \/ \{[^}]*proxy_pass http:\/\/honeypot-api:8000\/demo;/s, '/ must serve the demo screen')
assert.match(conf, /proxy_set_header X-Real-IP \$remote_addr;/, 'X-Real-IP must be overwritten for rate limits')
assert.doesNotMatch(conf, /proxy_pass [^;]*\$/, 'proxy_pass with variables needs a resolver')
assert.match(docker, /^FROM nginx:/m)
console.log('nginx config OK')

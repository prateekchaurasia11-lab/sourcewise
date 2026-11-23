import { readFile } from 'node:fs/promises';
import assert from 'node:assert/strict';

const source = await readFile(new URL('../static/api-client.js', import.meta.url), 'utf8');
const moduleUrl = (suffix) => 'data:text/javascript;base64,' + Buffer.from(source + '\n//' + suffix).toString('base64');
globalThis.document = { getElementById: () => ({ value: 'private-access-code' }) };

let calls = [];
globalThis.fetch = async (url, options) => {
  calls.push({ url, options });
  return Response.json({ hosted: true, backend: '' });
};
const disconnected = await import(moduleUrl('disconnected'));
await assert.rejects(disconnected.apiRequest('/api/analyze', { method: 'POST', body: 'document' }), /not connected/);
assert.equal(calls.length, 1);

calls = [];
globalThis.fetch = async (url, options) => {
  calls.push({ url, options });
  return url === '/deployment.json'
    ? Response.json({ hosted: true, backend: 'https://sourcewise-api.example' })
    : Response.json({ coverage: 0 });
};
const connected = await import(moduleUrl('connected'));
await connected.apiRequest('/api/analyze', { method: 'POST', body: 'document' });
assert.equal(calls[1].url, 'https://sourcewise-api.example/api/analyze');
assert.equal(calls[1].options.headers.get('Authorization'), 'Bearer private-access-code');
assert.equal(calls[1].options.body, 'document');
console.log('Hosted client checks passed: disconnected guard, backend routing and access-code header.');

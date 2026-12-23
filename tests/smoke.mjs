// Drives the real window over DevTools: drop files in, convert them all, check the results.
import fs from "node:fs";
import path from "node:path";
const [port, dir] = process.argv.slice(2);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fail = message => { console.error(message); process.exit(1); };
setTimeout(() => fail("timed out"), 120000);
let page;
while (!page) {
  try { page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(p => p.type === "page"); } catch {}
  if (!page) await sleep(250);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
const waiting = new Map();
let n = 0;
ws.onmessage = m => { const d = JSON.parse(m.data); waiting.get(d.id)?.(d.result ?? d); };
const send = (method, params = {}) => new Promise(r => { waiting.set(++n, r); ws.send(JSON.stringify({ id: n, method, params })); });
const js = async expression => (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result?.value;
const until = async (test, what, ms = 45000) => {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(100)) if (await js(test) === true) return;
  fail(`${what}: ${await js("JSON.stringify(typeof items === 'undefined' ? null : items.map(i => [i.name, i.state, i.error, i.problem]))")}`);
};
await until("typeof targets !== 'undefined' && Object.keys(targets).length > 0", "interface did not start");
await sleep(1000);
const files = fs.readdirSync(dir).map(f => path.join(dir, f));
for (const type of ["dragEnter", "dragOver", "drop"])
  await send("Input.dispatchDragEvent", { type, x: 300, y: 200, data: { items: [], files, dragOperationsMask: 1 } });
await until(`items.length === ${files.length} && items.every(i => i.size && !i.error)`, "files did not load");
await js("$('go').click()");
await until("items.every(i => i.state === 'done')", "conversion failed");
for (const name of ["clip.gif", "tone.mp3", "one.pdf", "two.pdf"])
  if (!(fs.statSync(path.join(dir, name), { throwIfNoEntry: false })?.size > 500)) fail(`missing ${name}`);
console.log("converted", (await js("items.map(i => i.outputs[0].split('\\\\').pop()).join(', ')")));
process.exit(0);

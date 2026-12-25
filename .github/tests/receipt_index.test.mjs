// Offline contract tests for the exact script embedded in the Space.
import { strict as assert } from "node:assert";
import { createHash, webcrypto } from "node:crypto";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";

const html = readFileSync(new URL("../../index.html", import.meta.url), "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const revision = "a".repeat(40);
const payload = '{"example":true}\n';
const sha = createHash("sha256").update(payload).digest("hex");
const digest = (text) => createHash("sha256").update(text).digest("hex");

function page(start=0, count=1) {
  return {partial: false, num_rows_total: count,
    rows: Array.from({length: Math.min(40, count-start)}, (_, i) => ({
      row_idx: start+i, truncated_cells: [],
      row: {path: "receipts/" + (start+i) + ".json", file_sha256: sha, detail: "<example>"}
    }))};
}
function indexResponse(rows=page(), pin=revision) {
  return new Response(JSON.stringify(rows), {headers: {"X-Revision": pin}});
}

class Element {
  constructor() {
    this.style = {};
    this.children = [];
    this.clientWidth = 380;
    this.textContent = "";
  }
  getContext() { return new Proxy({}, {get: () => () => {}}); }
  replaceChildren() { this.children = []; }
  appendChild(element) { this.children.push(element); }
  scrollIntoView() {}
  set innerHTML(_) { throw new Error("must render data as text"); }
}

function app(handler, crypto=webcrypto) {
  const elements = {}, requests = [], timers = new Set();
  const element = id => elements[id] ??= new Element();
  const context = createContext({
    AbortController, TextDecoder, window: {crypto},
    fetch(url, options) {
      requests.push({url, options});
      return handler(url, options);
    },
    setTimeout(fn, delay) {
      const timer = {fn, delay};
      timers.add(timer);
      return timer;
    },
    clearTimeout(timer) { timers.delete(timer); },
    document: {getElementById: element, createElement: () => new Element()}
  });
  const ready = runInContext(script, context);
  return {ready, requests, timers, element,
    run: (code) => runInContext(code, context),
    click: (i=0) => element("stream").children[i].onclick()};
}

test("one request per page, pinned selection, exact bytes, literal text", async () => {
  const view = app(url => {
    if (url.includes("offset=0")) return indexResponse(page(0,41));
    if (url.includes("offset=40")) return indexResponse(page(40,41));
    return new Response(payload);
  });
  await view.ready;
  assert.equal(view.requests.length, 1);
  assert.match(view.requests[0].url, /rows\?.*offset=0&length=40$/);
  assert.equal(view.element("range").textContent, "1–40 of 41");
  assert.equal(view.element("previous").disabled, true);
  assert.equal(view.element("next").disabled, false);
  assert.equal(view.element("stream").children.length, 40);
  assert.equal(view.element("stream").children[0].children[1].children[1].textContent, "<example>");
  await view.element("next").onclick();
  assert.equal(view.element("range").textContent, "41–41 of 41");
  assert.equal(view.element("next").disabled, true);
  await view.click();
  assert.equal(view.requests[2].url,
    "https://huggingface.co/datasets/SZLHOLDINGS/frontier-54-runs/resolve/" + revision + "/receipts/40.json");
  assert.match(view.element("verify").textContent, /^MATCH /);
  await view.element("previous").onclick();
  assert.equal(view.element("receipt-json").textContent, "");
  assert.equal(view.requests.length, 4);
  assert.deepEqual([...view.timers].map(t => t.delay), [120000]);
});

test("refresh waits for completion and stale content clears after a failed refresh", async () => {
  let release;
  const view = app(() => new Promise(resolve => {release=resolve;}));
  await view.run("loadReceipts()");
  assert.equal(view.requests.length,1);
  assert.deepEqual([...view.timers].map(t => t.delay), [12000]);
  release(indexResponse());
  await view.ready;
  assert.equal(view.element("stream").children.length,1);
  const refresh = [...view.timers][0].fn();
  release(new Response("", {status:503}));
  await refresh;
  assert.equal(view.run("RECEIPTS.length"),0);
  assert.equal(view.element("live").textContent, "Index unavailable");
  assert.equal(view.element("chain").onclick,null);
  assert.equal(view.element("range").textContent,"");
});

test("reject partial, unpinned, truncated, empty, over-limit and malformed pages", async () => {
  const truncated = page();
  truncated.rows[0].truncated_cells.push("path");
  const malformed = page();
  malformed.rows[0].row.path = "receipts/../bad.json";
  const cases = [
    indexResponse({...page(),partial:true}), indexResponse(page(),"main"),
    indexResponse(truncated), indexResponse(page(0,0)), indexResponse(malformed),
    new Response(" ".repeat(512*1024)+JSON.stringify(page()), {headers:{"X-Revision":revision}}),
    new Response("not json"), indexResponse(page(40,41))
  ];
  for (const response of cases) {
    const view = app(() => response);
    await view.ready;
    assert.equal(view.element("live").textContent, "Index unavailable");
    assert.equal(view.requests.length,1);
  }
});

test("selection distinguishes mismatches, missing hash, transport failure, size cap and no Web Crypto", async () => {
  for (const [file,expected,hash,crypto] of [
    [new Response("{}"),"MISMATCH",sha,webcrypto],
    [new Response(payload),"NOT COMPARED","UNKNOWN",webcrypto],
    [new Response("",{status:404}),"UNAVAILABLE",sha,webcrypto],
    [new Response(" ".repeat(2*1024*1024)+payload),"UNAVAILABLE",sha,webcrypto],
    [new Response(payload),"NOT COMPARED",sha,null]
  ]) {
    const data = page();
    data.rows[0].row.file_sha256=hash;
    const view = app(url => url.includes("/rows?") ? indexResponse(data) : file, crypto);
    await view.ready;
    await view.click();
    assert.ok(view.element("verify").textContent.startsWith(expected));
  }
});

test("previous selection cannot overwrite a later one", async () => {
  let release;
  const data = page(0,2);
  const jsonl = '{"id":1}\n{"id":2}\n';
  data.rows[1].row.path = "receipts/new file.jsonl";
  data.rows[1].row.file_sha256 = digest(jsonl);
  const view = app(url => {
    if (url.includes("/rows?")) return indexResponse(data);
    if (url.endsWith("0.json")) return new Promise(resolve => {release=resolve;});
    return new Response(jsonl);
  });
  await view.ready;
  const slow = view.click(0);
  await view.click(1);
  assert.ok(view.requests[1].options.signal.aborted);
  assert.ok(view.requests[2].url.endsWith("new%20file.jsonl"));
  release(new Response("{}"));
  await slow;
  assert.equal(view.element("receipt-json").textContent,jsonl);
  assert.match(view.element("verify").textContent,/^MATCH /);
});

test("a stalled request reaches its deadline and schedules one retry", async () => {
  const view = app((url, {signal}) => new Promise((_, reject) => {
    signal.addEventListener("abort", () => reject(signal.reason), {once: true});
  }));
  const [deadline] = [...view.timers];
  assert.equal(deadline.delay, 12000);
  deadline.fn();
  await view.ready;
  assert.equal(view.element("live").textContent,"Index unavailable");
  assert.deepEqual([...view.timers].map(t => t.delay), [120000]);
});

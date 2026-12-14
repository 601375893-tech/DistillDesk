const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

function abortError() {
  const err = new Error("aborted");
  err.name = "AbortError";
  return err;
}

class Element {
  constructor(id) {
    this.id = id;
    this.hidden = false;
    this.disabled = false;
    this.style = {};
    this.dataset = {};
    this.className = "";
    this.textContent = "";
    this.value = "";
    this.files = [];
    this.classList = { toggle: () => {} };
  }
  setAttribute(name, value) { this[name] = name === "disabled" ? true : value; }
  removeAttribute(name) { if (name === "disabled") this.disabled = false; else delete this[name]; }
  addEventListener(name, fn) { this["on" + name] = fn; }
  showModal() { this.open = true; }
  close() { this.open = false; if (this.onclose) this.onclose({ target: this }); }
  getBoundingClientRect() { return { left: 0, right: 100, top: 0, bottom: 100 }; }
}

function makeFile(size) {
  return {
    name: "video.mp4",
    size,
    slice(start, end) {
      const length = end - start;
      return { async arrayBuffer() { return new Uint8Array(length).fill(7).buffer; } };
    },
  };
}

function makeHarness(route) {
  const elements = new Map();
  const get = (id) => {
    if (!elements.has(id)) elements.set(id, new Element(id));
    return elements.get(id);
  };
  const calls = [];
  const context = {
    console,
    setTimeout,
    clearTimeout,
    AbortController,
    btoa: (value) => Buffer.from(value, "binary").toString("base64"),
    window: { addEventListener: () => {} },
    document: {
      querySelector(selector) {
        if (selector === "#upload-progress span") return get("upload-bar-span");
        if (selector.startsWith("#")) return get(selector.slice(1));
        return get(selector);
      },
      querySelectorAll() { return []; },
    },
    fetch: async (url, options = {}) => {
      if (options.signal?.aborted && !String(url).includes("/api/uploads")) throw abortError();
      const body = options.body ? JSON.parse(options.body) : undefined;
      calls.push({ url, body });
      if (url === "/api/config") return json({ csrf: "token", max_file_bytes: 100, chunk_bytes: 4 });
      if (url === "/api/library") return json({sources: [], categories: [], collections: []});
      if (url === "/api/extraction/capabilities") return json({});
      return route(url, body, options);
    },
  };
  context.window.window = context.window;
  vm.createContext(context);
  const source = ["library.js","app.js"].map(name => fs.readFileSync(path.join(__dirname, "..", "web", name), "utf8")).join("\n");
  vm.runInContext(source + "\nthis.__uploadApiForTests={uploadFile,cancelActiveUpload,folderEntries,uploadFolder,createFolderTask,openTask,closeModal,importForm,navigate};", context);
  return { context, elements, calls, api: context.__uploadApiForTests };
}

function json(value, ok = true) {
  return { ok, async json() { return value; } };
}

async function settle() {
  await Promise.resolve();
  await Promise.resolve();
}

async function waitReady(h) {
  for (let i = 0; i < 20; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0));
    if (h.calls.some((c) => c.url === "/api/library")) return;
  }
  throw new Error("app did not finish initial config load");
}

async function waitForCall(h, suffix) {
  for (let i = 0; i < 20; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0));
    if (h.calls.some((c) => String(c.url).endsWith(suffix))) return;
  }
  throw new Error("missing call " + suffix);
}

async function testCreateErrorIsPreserved() {
  const h = makeHarness(async (url) => {
    if (url === "/api/uploads") return json({ error: "磁盘空间不足" }, false);
    throw new Error("unexpected " + url);
  });
  await waitReady(h);
  await assert.rejects(() => h.api.uploadFile(makeFile(8), h.elements.get("submit-import")), /磁盘空间不足/);
  assert(!h.calls.some((c) => String(c.url).endsWith("/cancel")), "create failure must not be reported as user cancel");
}

async function testCancelDuringCreateCleansCreatedUpload() {
  const create = deferred();
  const h = makeHarness(async (url) => {
    if (url === "/api/uploads") return create.promise;
    if (url === "/api/uploads/u1/cancel") return json({});
    throw new Error("unexpected " + url);
  });
  await waitReady(h);
  const upload = h.api.uploadFile(makeFile(8), h.elements.get("submit-import"));
  await settle();
  h.api.cancelActiveUpload();
  create.resolve(json({ id: "u1" }));
  await assert.rejects(() => upload, /上传已取消/);
  assert(h.calls.some((c) => c.url === "/api/uploads/u1/cancel"), "created upload must be cancelled after delayed create response");
}

async function testChunkOffsetsAndSuccess() {
  const chunks = [];
  const h = makeHarness(async (url, body) => {
    if (url === "/api/uploads") return json({ id: "u2" });
    if (url === "/api/uploads/u2/chunk") {
      chunks.push(body.offset);
      return json({ offset: body.offset + Buffer.from(body.content, "base64").length });
    }
    if (url === "/api/uploads/u2/complete") return json({ id: 42 });
    throw new Error("unexpected " + url);
  });
  await waitReady(h);
  const source = await h.api.uploadFile(makeFile(10), h.elements.get("submit-import"));
  assert.deepStrictEqual(chunks, [0, 4, 8]);
  assert.deepStrictEqual(source, { id: 42 });
}

async function testCompleteDisablesCancelAndDoesNotCancel() {
  const complete = deferred();
  const h = makeHarness(async (url, body) => {
    if (url === "/api/uploads") return json({ id: "u3" });
    if (url === "/api/uploads/u3/chunk") return json({ offset: body.offset + Buffer.from(body.content, "base64").length });
    if (url === "/api/uploads/u3/complete") return complete.promise;
    if (url === "/api/uploads/u3/cancel") return json({});
    throw new Error("unexpected " + url);
  });
  await waitReady(h);
  const upload = h.api.uploadFile(makeFile(4), h.elements.get("submit-import"));
  await waitForCall(h, "/complete");
  assert.strictEqual(h.elements.get("cancel-upload").disabled, true);
  h.api.cancelActiveUpload();
  complete.resolve(json({ id: 7 }));
  const source = await upload;
  assert.deepStrictEqual(source, { id: 7 });
  assert(!h.calls.some((c) => c.url === "/api/uploads/u3/cancel"), "complete phase must not race with cancel");
}

async function testFolderFilteringAndFailureContinues() {
  let id=0;
  const h=makeHarness(async(url,body)=>{
    if(url==="/api/tasks")return json({id:77,source_ids:body.source_ids});
    if(url==="/api/uploads") { if(body.name==="bad.txt")return json({error:"读入失败"},false);return json({id:"batch"+(++id)}); }
    if(url.endsWith("/chunk"))return json({offset:body.offset+Buffer.from(body.content,"base64").length});
    if(url.endsWith("/complete"))return json({id});
    throw Error(url);
  });
  await waitReady(h);
  const file=(name,relative,size=4)=>Object.assign(makeFile(size),{name,webkitRelativePath:relative});
  const entries=h.api.folderEntries([
    file("good.txt","资料/子目录/good.txt"),file("bad.txt","资料/bad.txt"),file("last.MD","资料/last.MD"),
    file("secret.txt","资料/.hidden/secret.txt"),file("data.exe","资料/data.exe"),file("empty.txt","资料/empty.txt",0),file("huge.mp4","资料/huge.mp4",101)
  ]);
  await h.api.uploadFolder(entries);
  assert.deepStrictEqual(Array.from(entries,e=>e.status),["success","failed","success","skipped","skipped","skipped","skipped"]);
  assert.strictEqual(entries[0].path,"资料/子目录/good.txt");
  const taskCalls=h.calls.filter(c=>c.url==="/api/tasks");
  assert.strictEqual(taskCalls.length,1);
  assert.deepStrictEqual(taskCalls[0].body.source_ids,[1,2]);
  assert.strictEqual(taskCalls[0].body.title,"资料（部分导入）");
  assert.strictEqual(entries.task.id,77);
  assert.strictEqual(h.calls.filter(c=>c.url==="/api/uploads").length,3);
}
async function testFolderCancelDuringCreateCleansSessionAndStopsRest() {
  const create=deferred();
  const h=makeHarness(async(url)=>{
    if(url==="/api/uploads")return create.promise;
    if(url.endsWith("/cancel"))return json({});
    throw Error(url);
  });
  await waitReady(h);
  const entries=h.api.folderEntries([Object.assign(makeFile(4),{name:"a.txt"}),Object.assign(makeFile(4),{name:"b.txt"})]);
  const run=h.api.uploadFolder(entries);await waitForCall(h,"/api/uploads");
  h.api.cancelActiveUpload();create.resolve(json({id:"cancelled-folder"}));await run;
  assert.deepStrictEqual(Array.from(entries,e=>e.status),["cancelled","cancelled"]);
  assert(h.calls.some(c=>c.url==="/api/uploads/cancelled-folder/cancel"));
  assert.strictEqual(h.calls.filter(c=>c.url==="/api/uploads").length,1);
  assert(!h.calls.some(c=>c.url==="/api/tasks"));
}
async function testFolderCancelDuringCompletePreservesSuccessAndLocksNavigation() {
  const complete=deferred();
  const h=makeHarness(async(url,body)=>{
    if(url==="/api/tasks")return json({id:88});
    if(url==="/api/uploads")return json({id:"folder-cancel"});
    if(url.endsWith("/chunk"))return json({offset:body.offset+Buffer.from(body.content,"base64").length});
    if(url.endsWith("/complete"))return complete.promise;
    throw Error(url);
  });
  await waitReady(h);
  const entries=h.api.folderEntries([Object.assign(makeFile(4),{name:"a.txt"}),Object.assign(makeFile(4),{name:"b.txt"})]);
  const run=h.api.uploadFolder(entries);
  await waitForCall(h,"/complete");
  h.elements.get("modal").open=true;
  h.api.closeModal();assert.strictEqual(h.elements.get("modal").open,true);
  const before=h.calls.length;await h.api.navigate("tasks");assert.strictEqual(h.calls.length,before);
  assert.strictEqual(h.elements.get("folder-tab").disabled,true);
  await assert.rejects(()=>h.api.uploadFolder(entries),/已有导入任务/);
  h.api.cancelActiveUpload();complete.resolve(json({id:19}));await run;
  assert.deepStrictEqual(Array.from(entries,e=>e.status),["success","cancelled"]);
  assert.strictEqual(h.calls.filter(c=>c.url==="/api/uploads").length,1);
  assert.strictEqual(h.elements.get("folder-tab").disabled,false);
  const grouped=h.calls.filter(c=>c.url==="/api/tasks");
  assert.strictEqual(grouped.length,1);
  assert.deepStrictEqual(grouped[0].body.source_ids,[19]);
  assert(grouped[0].body.title.includes("部分导入"));
}

async function testFolderDedupAndTaskRetryWithoutReupload(){
  let taskAttempts=0;
  const h=makeHarness(async(url,body)=>{
    if(url==="/api/uploads")return json({id:"duplicate"});
    if(url.endsWith("/chunk"))return json({offset:body.offset+Buffer.from(body.content,"base64").length});
    if(url.endsWith("/complete"))return json({id:5});
    if(url==="/api/tasks"){taskAttempts++;return taskAttempts===1?json({error:"临时失败"},false):json({id:99});}
    throw Error(url);
  });
  await waitReady(h);
  const entries=h.api.folderEntries(["a.txt","b.txt"].map(name=>Object.assign(makeFile(4),{name,webkitRelativePath:"同一课程/"+name})));
  await h.api.uploadFolder(entries,"整理课程方法");
  assert(entries.taskError.includes("无需重新上传"));
  const uploadCount=h.calls.filter(c=>c.url==="/api/uploads").length;
  await h.api.createFolderTask(entries);
  assert.strictEqual(entries.task.id,99);
  assert.strictEqual(entries.taskError,"");
  assert.strictEqual(h.calls.filter(c=>c.url==="/api/uploads").length,uploadCount);
  const requests=h.calls.filter(c=>c.url==="/api/tasks");
  assert.deepStrictEqual(requests[0].body.source_ids,[5]);
  assert.strictEqual(requests[0].body.title,"同一课程");
  assert.strictEqual(requests[0].body.purpose,"整理课程方法");
  assert.strictEqual(requests[0].body.creation_key,requests[1].body.creation_key);
  await h.api.createFolderTask(entries);
  assert.strictEqual(taskAttempts,2);
}
async function testStudioFolderWaitsForExplicitTask(){
  let count=0;
  const h=makeHarness(async(url,body)=>{
    if(url==="/api/uploads")return json({id:"studio-"+(++count)});
    if(url.endsWith("/chunk"))return json({offset:body.offset+Buffer.from(body.content,"base64").length});
    if(url.endsWith("/complete"))return json({id:count});
    throw Error(url);
  });
  await waitReady(h);
  const entries=h.api.folderEntries(["a.txt","b.txt"].map(name=>Object.assign(makeFile(4),{name,webkitRelativePath:"同一课程/"+name})));
  await h.api.uploadFolder(entries,"","",false);
  assert.deepStrictEqual(Array.from(entries,e=>e.sourceId),[1,2]);
  assert(!h.calls.some(c=>c.url==="/api/tasks"));
}
async function testAllSkippedCreatesNoTask(){
  const h=makeHarness(async(url)=>{throw Error("unexpected "+url);});
  await waitReady(h);
  const entries=h.api.folderEntries([Object.assign(makeFile(0),{name:"empty.txt"})]);
  await h.api.uploadFolder(entries);
  assert(!h.calls.some(c=>c.url==="/api/tasks"||c.url==="/api/uploads"));
}

async function testWaitingTaskHidesPacketUntilEvidenceReady(){
  let ready=false;
  const h=makeHarness(async(url)=>{
    if(url==="/api/tasks/44")return json({id:44,title:"课程合集",purpose:"提炼方法",source_ids:[1,2],sources:[{id:1,title:"讲义"},{id:2,title:"截图"}],pending_source_ids:ready?[]:[2],status:ready?"WAITING_RESULT":"WAITING_INPUT",segments:[],version:0});
    throw Error(url);
  });
  await waitReady(h);
  await h.api.openTask(44);
  const pending=h.elements.get("content").innerHTML;
  assert(pending.includes("课程合集")&&pending.includes("2 份"));
  assert(pending.includes("正在等待 1 份"));
  assert(!pending.includes("下载 Codex 任务包")&&!pending.includes("回填蒸馏结果"));
  ready=true;await h.api.openTask(44);
  const done=h.elements.get("content").innerHTML;
  assert(done.includes("下载 Codex 任务包")&&done.includes("回填蒸馏结果"));
}

(async () => {
  await testCreateErrorIsPreserved();
  await testCancelDuringCreateCleansCreatedUpload();
  await testChunkOffsetsAndSuccess();
  await testCompleteDisablesCancelAndDoesNotCancel();
  await testFolderFilteringAndFailureContinues();
  await testFolderCancelDuringCompletePreservesSuccessAndLocksNavigation();
  await testFolderCancelDuringCreateCleansSessionAndStopsRest();
  await testFolderDedupAndTaskRetryWithoutReupload();
  await testStudioFolderWaitsForExplicitTask();
  await testAllSkippedCreatesNoTask();
  await testWaitingTaskHidesPacketUntilEvidenceReady();
  console.log("11 upload ui tests passed");
})().catch((err) => {
  console.error(err);
  process.exit(1);
});

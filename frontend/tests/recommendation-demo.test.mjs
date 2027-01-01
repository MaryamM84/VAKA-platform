import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import vm from "node:vm";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
const jsxRuntime = require("react/jsx-runtime");

async function loadPanel(respond, tasks = []) {
  const file = new URL("../src/components/home/RecommendedTasks.tsx", import.meta.url);
  const { outputText } = ts.transpileModule(fs.readFileSync(file, "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  });
  const calls = [];
  const states = [];
  const effects = [];
  const exports = {};
  let renderState;
  class ApiRequestError extends Error {
    constructor(status) {
      super(String(status));
      this.status = status;
    }
  }
  const imports = {
    "next/link": { default: ({ href, children }) => jsxRuntime.jsx("a", { href, children }) },
    react: {
      useEffect: effect => effects.push(effect),
      useState: initial => [initial?.phase === "hidden" && renderState ? renderState : initial, value => states.push(value)],
    },
    "react/jsx-runtime": jsxRuntime,
    "@/app/user/tasks/TaskVisuals": { TaskIcon: () => null },
    "./HomeIcon": { default: () => null },
    "./RecommendedTasks.module.css": { default: new Proxy({}, { get: (_, className) => className }) },
    "@/lib/auth-api": { getAccessToken: () => "token" },
    "@/lib/task-api": {
      ApiRequestError,
      async apiRequest(path, { signal }) {
        calls.push({ path, signal });
        return respond(path, ApiRequestError);
      },
    },
  };
  vm.runInNewContext(outputText, {
    exports, AbortController, require: name => imports[name],
    requestAnimationFrame: callback => callback(), cancelAnimationFrame() {},
  });
  exports.default({ tasks });
  const cleanups = effects.map(effect => effect());
  await new Promise(resolve => setImmediate(resolve));
  cleanups.forEach(cleanup => cleanup());
  renderState = states.at(-1);
  return { calls, state: renderState, html: renderToStaticMarkup(exports.default({ tasks })) };
}

const endpoint = "/api/discovery/recommendations/";

test("passes the fixture ID when the recommendation endpoint requires synthetic inputs", async () => {
  const { calls, state } = await loadPanel((path, ApiRequestError) => {
    if (path === endpoint) throw new ApiRequestError(400);
    return { is_demo: true, recommendations: [] };
  });
  assert.deepEqual(calls.map(call => call.path), [endpoint, `${endpoint}?demo_worker_id=W001`]);
  assert.equal(calls[0].signal, calls[1].signal);
  assert.equal(state.phase, "ready");
  assert.equal(state.result.is_demo, true);
});

test("uses the live response directly and does not retry permission or rate-limit errors", async () => {
  const live = await loadPanel(() => ({ is_demo: false, recommendations: [] }));
  assert.deepEqual(live.calls.map(call => call.path), [endpoint]);
  assert.equal(live.state.phase, "ready");

  for (const status of [403, 429]) {
    const result = await loadPanel((_, ApiRequestError) => { throw new ApiRequestError(status); });
    assert.deepEqual(result.calls.map(call => call.path), [endpoint]);
  }
});

test("shows recommendation badges with one distance and only links to live task details", async () => {
  const recommendations = [{ task_id: "sample/id", title: "تمرین مکالمه زبان انگلیسی", score: 0.82, distance_km: 0.8, match_reasons: [
    "تناسب دسته‌بندی یا مهارت با پروفایل شما",
    "فاصله تقریبی: 0.8 کیلومتر",
    "زمان اجرای کار با زمان آزاد شما سازگار است",
  ] }];
  const demo = await loadPanel(() => ({ is_demo: true, recommendations }));
  assert.match(demo.html, /پیشنهادهای نمونه/);
  assert.match(demo.html, /مهارت مرتبط/);
  assert.match(demo.html, /زمان مناسب/);
  assert.doesNotMatch(demo.html, /علایق مشترک|\/marketplace\/tasks\//);
  assert.equal(demo.html.match(/کیلومتر/g)?.length, 1);
  assert.match(demo.html, /<progress[^>]*value="82"/);

  const live = await loadPanel(() => ({ is_demo: false, recommendations }));
  assert.match(live.html, /href="\/marketplace\/tasks\/sample%2Fid"/);
});

import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import vm from "node:vm";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);

function loadComponent(path, imports = {}) {
  const source = fs.readFileSync(new URL(path, import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  });
  const exports = {};
  vm.runInNewContext(outputText, {
    URL, exports, require(name) {
      if (name.endsWith(".module.css")) return { default: {} };
      return imports[name] ?? require(name);
    },
  });
  return exports;
}

const { CompletionDocuments } = loadComponent("../src/components/completion/CompletionDocuments.tsx", {
  "@/components/employer-workflow/shared": { WorkflowIcon: () => null },
  "./CompletionParts": { Confirm: () => null },
});
const { FilePreview } = loadComponent("../src/app/admin/disputes/[disputeId]/FilePreview.tsx");

test("delivery document names render as text and only allowed URLs become links", () => {
  const label = "<b>north & west";
  const valid = "https://files.example/" + encodeURIComponent(label) + ".pdf";
  const links = [valid, "ftp://files.example/omit.pdf", "file://example/document", "https://guest@files.example/private.pdf"];
  for (const compact of [true, false]) {
    const html = renderToStaticMarkup(createElement(CompletionDocuments, { links, compact }));
    assert.ok(html.includes('href="' + valid + '"'));
    assert.ok(html.includes("&lt;b&gt;north &amp; west.pdf"));
    assert.doesNotMatch(html, /<b>north|omit\.pdf|file:\/\/example|private\.pdf/);
  }
});

test("dispute preview isolates plain text, supports PDFs and excludes active document types", () => {
  const render = type => renderToStaticMarkup(createElement(FilePreview, {
    url: "blob:https://vaka.example/document", name: "report", type,
  }));
  assert.match(render("text/plain; charset=utf-8"), /sandbox=""/);
  assert.match(render("application/pdf"), /<iframe/);
  assert.match(render("image/png"), /<img/);
  for (const type of ["text/html", "application/xhtml+xml", "application/octet-stream"]) {
    assert.doesNotMatch(render(type), /<iframe|<img|blob:/);
  }
});

test("task detail renders user-supplied title and description as text", () => {
  const { default: TaskDetail } = loadComponent("../src/components/TaskDetail/TaskDetail.tsx", {
    "next/navigation": { useRouter: () => ({}) },
    "@/components/bids/BidSubmissionButton": { default: () => null },
    "@/components/completion/Reviews": { EmployerRating: () => null },
    "@/lib/request-errors": {},
    "@/lib/task-api": {},
    "@/lib/auth-api": {},
  });
  const examples = [
    {
      title: "<em>north</em>", description: "<b>east & west</b>",
      escapedTitle: "&lt;em&gt;north&lt;/em&gt;", escapedDescription: "&lt;b&gt;east &amp; west&lt;/b&gt;",
    },
    {
      title: "<strong>Test</strong>", description: '<script type="text/plain">TEST</script> Tom & Jerry "Test"',
      escapedTitle: "&lt;strong&gt;Test&lt;/strong&gt;",
      escapedDescription: "&lt;script type=&quot;text/plain&quot;&gt;TEST&lt;/script&gt; Tom &amp; Jerry &quot;Test&quot;",
    },
  ];
  for (const { title, description, escapedTitle, escapedDescription } of examples) {
    const task = { id: "sample", title, description, wageBudgetAmount: 100, estimatedDurationMinutes: 30 };
    const html = renderToStaticMarkup(createElement(TaskDetail, { task, onBack() {} }));
    assert.ok(html.includes(escapedTitle));
    assert.ok(html.includes(escapedDescription));
    assert.ok(!html.includes(title));
    assert.ok(!html.includes(description));
  }
});

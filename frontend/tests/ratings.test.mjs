import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import ts from "typescript";

function load(name, deps) {
  const source = fs.readFileSync(new URL("../src/lib/" + name + ".ts", import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  });
  const exports = {};
  vm.runInNewContext(outputText, { exports, require: (key) => deps[key] });
  return exports;
}

const review = {
  rating_id: "r1",
  task_id: "t1",
  task_title: "Delivery",
  reviewer_role: "EMPLOYER",
  reviewer: { full_name: "Ali" },
  reviewee: { user_id: "me" },
  score: 5,
  comment: "Thanks",
  created_at: "2026-01-02T00:00:00Z",
};

function clients(apiRequest) {
  class ApiRequestError extends Error {
    status = 404;
  }
  const deps = { "./task-api": { apiRequest, ApiRequestError } };
  const ratings = load("ratings-api", deps);
  const notices = load("notifications", { ...deps, "./ratings-api": ratings });
  return { ...ratings, ...notices, ApiRequestError };
}

test("eligibility is read-only and posting sends only score and trimmed comment", async () => {
  const api = clients(async (url, options) => ({ url, options }));
  const signal = new AbortController().signal;
  const check = await api.getEligibility("a/b", signal);
  assert.equal(check.url, "/api/tasks/a%2Fb/rating-eligibility/");
  assert.equal(check.options.signal, signal);
  const sent = await api.submitRating("t1", 4, "  Great  ");
  assert.equal(sent.url, "/api/tasks/t1/ratings/");
  assert.equal(sent.options.method, "POST");
  assert.deepEqual(JSON.parse(sent.options.body), { score: 4, comment: "Great" });
});

test("reviews have stable individual IDs even with identical scores and link to the recipient's task", async () => {
  const api = clients(async (url) => {
    assert.equal(url, "/api/users/me/reviews/?page=2&page_size=25");
    return {
      next: "next",
      results: [
        review,
        { ...review, rating_id: "r2", task_id: "t2", reviewer_role: "EXECUTOR", comment: "" },
        { ...review, rating_id: "other", reviewee: { user_id: "other" } },
      ],
    };
  });
  const batch = await api.sources(false, "me").reviewPages(2);
  assert.equal(batch.more, true);
  assert.equal(batch.items.length, 2);
  assert.equal(batch.items[0].href, "/user/tasks/t1/completion");
  assert.equal(batch.items[0].facts.at(-1)[1], "Thanks");
  assert.equal(batch.items[1].href, "/employer/tasks/t2/review");
  assert.equal(batch.items[1].facts.length, 2);
  assert.deepEqual(
    Array.from(api.mergeNotices([batch, batch]), (n) => n.id),
    ["rating:r1", "rating:r2"],
  );
});

test("no review requests for admins, unavailable public profiles yield no notifications", async () => {
  const api = clients(async () => {
    throw new api.ApiRequestError();
  });
  assert.equal(api.sources(true, "admin").reviewPages, undefined);
  assert.equal((await api.sources(false, "user").reviewPages(1)).items.length, 0);
});

test("review service failures are not mistaken for an empty list", async () => {
  const api = clients(async () => {
    throw new Error("offline");
  });
  await assert.rejects(api.sources(false, "user").reviewPages(1), /offline/);
});

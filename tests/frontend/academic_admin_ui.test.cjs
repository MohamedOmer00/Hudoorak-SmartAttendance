"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");
const { JSDOM } = require("jsdom");

const htmlPath = path.resolve(__dirname, "../../frontend/academic_admin/index.html");
const html = fs.readFileSync(htmlPath, "utf8");
const inlineScripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);

test("academic admin inline JavaScript parses", () => {
  assert.equal(inlineScripts.length, 1, "expected one inline application script");
  for (const script of inlineScripts) new vm.Script(script);
});

test("academic structure administrator can activate context and create a stage without roles.assign", async () => {
  const requests = [];
  const dom = new JSDOM(html, {
    url: "http://hudoorak.test/",
    runScripts: "dangerously",
    beforeParse(window) {
      window.fetch = async (url, options = {}) => {
        const method = options.method || "GET";
        requests.push({ url: String(url), method, headers: options.headers || {}, body: options.body || null });
        let payload = {};
        if (String(url).includes("/auth/csrf")) payload = { csrf_token: "csrf-test" };
        else if (String(url).includes("/auth/me")) payload = { id: "academic-user" };
        else if (String(url).includes("/auth/contexts")) payload = {
          contexts: [{ organization_id: 1, organization_name: "Institution", branches: [{ id: 2, name: "Branch" }] }],
        };
        else if (String(url).includes("/auth/context?")) payload = {
          permissions: ["academic.structure.manage"],
          organization: { name: "Institution" },
          branch: { name: "Branch" },
        };
        else if (method === "POST" && String(url).endsWith("/resources/stages")) payload = { id: 73 };
        else if (String(url).includes("/resources/")) payload = { items: [] };
        return { ok: true, status: 200, json: async () => payload };
      };
    },
  });

  const { window } = dom;
  const waitFor = async (predicate, label) => {
    for (let attempt = 0; attempt < 80; attempt += 1) {
      if (predicate()) return;
      await new Promise((resolve) => window.setTimeout(resolve, 10));
    }
    throw new Error("Timed out waiting for " + label);
  };

  await waitFor(
    () => window.document.getElementById("context").textContent.includes("Institution"),
    "academic context activation",
  );
  assert.equal(window.document.getElementById("structurePanel").classList.contains("hidden"), false);
  assert.equal(window.document.getElementById("enrollmentPanel").classList.contains("hidden"), true);
  assert.equal(
    requests.some((r) => r.url.includes("/auth/context?") && !r.url.includes("roles.assign")),
    true,
  );

  const kind = window.document.getElementById("kind");
  kind.value = "stages";
  kind.dispatchEvent(new window.Event("change", { bubbles: true }));
  const form = window.document.getElementById("resourceForm");
  form.elements.department_id.value = "12";
  form.elements.code.value = "STAGE-1";
  form.elements.name.value = "السنة الأولى";
  form.elements.sequence_no.value = "1";
  form.elements.status.value = "active";
  form.dispatchEvent(new window.Event("submit", { bubbles: true, cancelable: true }));

  await waitFor(
    () => window.document.getElementById("resourceMsg").textContent.includes("73"),
    "stage creation response",
  );
  const create = requests.find((r) => r.method === "POST" && r.url.endsWith("/resources/stages"));
  assert.ok(create, "expected a stage create request");
  assert.deepEqual(JSON.parse(create.body), {
    department_id: 12,
    code: "STAGE-1",
    name: "السنة الأولى",
    sequence_no: 1,
    status: "active",
  });
  assert.equal(create.headers["X-Organization-ID"], "1");
  assert.equal(create.headers["X-Branch-ID"], "2");
  dom.window.close();
});

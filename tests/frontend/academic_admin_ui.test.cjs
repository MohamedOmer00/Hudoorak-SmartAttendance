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


test("historical mapping UI loads legacy IDs and previews an explicit stage selection", async () => {
  const requests = [];
  const dom = new JSDOM(html, {
    url: "http://hudoorak.test/",
    runScripts: "dangerously",
    beforeParse(window) {
      window.fetch = async (url, options = {}) => {
        const method = options.method || "GET";
        const request = {
          url: String(url),
          method,
          headers: options.headers || {},
          body: options.body || null,
        };
        requests.push(request);
        let payload = {};
        if (String(url).includes("/auth/csrf")) payload = { csrf_token: "csrf-test" };
        else if (String(url).includes("/auth/me")) payload = { id: "academic-user" };
        else if (String(url).includes("/auth/contexts")) payload = {
          contexts: [{ organization_id: 1, organization_name: "Institution", branches: [{ id: 2, name: "Branch" }] }],
        };
        else if (String(url).includes("/auth/context?")) payload = {
          permissions: ["academic.structure.manage", "academic.enrollments.manage"],
          organization: { name: "Institution" },
          branch: { name: "Branch" },
        };
        else if (String(url).includes("/historical-mappings/unmapped")) payload = {
          levels: [{ study_level_id: 10, specialization_id: 4, department_id: 5, code: "L1", name: "Legacy L1" }],
          terms: [{ academic_term_id: 20, academic_year_id: 3, code: "S1", name: "Legacy S1", starts_on: "2026-09-01", ends_on: "2027-01-15" }],
          branch_unmapped_counts: { academic_groups: 1, student_term_enrollments: 2 },
          stages: [{ id: 7, department_id: 5, code: "Y1", name: "Stage One", status: "active" }],
        };
        else if (method === "POST" && String(url).endsWith("/historical-mappings/preview")) payload = {
          id: 88,
          status: "ready",
          blocker_count: 0,
          mapped_rows: 6,
          counts: { study_levels: 1, academic_terms: 1, academic_groups: 1 },
        };
        else if (String(url).includes("/resources/")) payload = { items: [] };
        else if (String(url).endsWith("/enrollments")) payload = { items: [] };
        return { ok: true, status: 200, json: async () => payload };
      };
    },
  });

  const { window } = dom;
  const waitFor = async (predicate, label) => {
    for (let attempt = 0; attempt < 100; attempt += 1) {
      if (predicate()) return;
      await new Promise((resolve) => window.setTimeout(resolve, 10));
    }
    throw new Error("Timed out waiting for " + label);
  };

  await waitFor(
    () => window.document.getElementById("context").textContent.includes("Institution"),
    "academic context activation",
  );
  assert.equal(window.document.getElementById("historicalMappingPanel").classList.contains("hidden"), false);

  window.document.getElementById("loadUnmapped").click();
  await waitFor(
    () => window.document.getElementById("historicalPayload").value.includes('"study_level_id": 10'),
    "legacy source IDs loaded",
  );
  const plan = JSON.parse(window.document.getElementById("historicalPayload").value);
  plan.levels[0].academic_stage_id = 7;
  plan.terms[0].academic_stage_id = 7;
  window.document.getElementById("historicalPayload").value = JSON.stringify(plan, null, 2);
  window.document.getElementById("previewHistorical").click();

  await waitFor(
    () => window.document.getElementById("historicalBatchId").value === "88",
    "historical mapping preview response",
  );
  const preview = requests.find((r) => r.method === "POST" && r.url.endsWith("/historical-mappings/preview"));
  assert.ok(preview, "expected a historical mapping preview request");
  assert.deepEqual(JSON.parse(preview.body), plan);
  assert.equal(preview.headers["X-Organization-ID"], "1");
  assert.equal(preview.headers["X-Branch-ID"], "2");
  dom.window.close();
});

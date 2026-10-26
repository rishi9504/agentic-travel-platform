import { test, expect } from "@playwright/test";
const api = "http://127.0.0.1:8018";
async function login(
  page: import("@playwright/test").Page,
  name = "Browser admin",
) {
  await page.goto("/");
  await page.getByRole("button", { name: new RegExp(name) }).click();
}
test("runtime request, clarification, repeated stages, refresh and narrow keyboard layout", async ({
  page,
}) => {
  await login(page);
  await page.getByRole("link", { name: "Run", exact: true }).click();
  await page.getByLabel("Query", { exact: true }).fill("Hello");
  await page
    .getByRole("button", { name: "Submit request", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Runtime result" }),
  ).toBeVisible();
  await expect(page.getByText("SUCCEEDED", { exact: true })).toBeVisible();
  const first = page.url();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Runtime result" }),
  ).toBeVisible();
  expect(page.url()).toBe(first);
  await page.getByRole("button", { name: "New query" }).click();
  await page.getByLabel("Query", { exact: true }).fill("Find a quiet stop");
  await page.getByLabel("Environment", { exact: true }).selectOption("DEV");
  await page
    .getByRole("button", { name: "Submit request", exact: true })
    .click();
  await expect(
    page.getByText("NEEDS_CLARIFICATION", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("Query", { exact: true }).fill("Find a quiet stop");
  await page.getByLabel("Entity route", { exact: true }).fill("route-one");
  await page
    .getByRole("button", { name: "Submit request", exact: true })
    .click();
  await expect(page.getByText("SUCCEEDED", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Parent request" }),
  ).toBeVisible();
  await expect(
    page.getByText("Choose execution plan", { exact: true }),
  ).toHaveCount(2);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(
    page.getByRole("link", { name: "Build", exact: true }),
  ).toBeVisible();
  expect((await page.locator("aside").boundingBox())!.height).toBeLessThan(300);
  await page.screenshot({
    path: test.info().outputPath("runtime-mobile.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.getByRole("button", { name: "New query" }).click();
  await page.getByLabel("Query", { exact: true }).fill("Find a quiet stop");
  await page.getByLabel("Entity route", { exact: true }).fill("route-one");
  await page
    .getByRole("button", { name: "Submit request", exact: true })
    .focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("BLOCKED", { exact: true })).toBeVisible();
});
test("lost response retries exact receipt; runtime-only identity makes no Studio reads", async ({
  page,
}) => {
  const calls: { body: string | null; key: string | undefined }[] = [];
  let lost = true;
  await page.route(api + "/runtime/requests", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    calls.push({
      body: route.request().postData(),
      key: route.request().headers()["idempotency-key"],
    });
    if (lost) {
      lost = false;
      await route.fetch();
      await route.abort("failed");
    } else await route.continue();
  });
  const privileged: string[] = [];
  page.on("request", (r) => {
    if (
      r.url().startsWith(api) &&
      /\/(agents|audit-events)(\/|\?|$)/.test(new URL(r.url()).pathname)
    )
      privileged.push(r.url());
  });
  await login(page, "Browser consumer");
  await page.getByLabel("Query", { exact: true }).fill("Hello");
  await page
    .getByRole("button", { name: "Submit request", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Retry same intent", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Runtime result" }),
  ).toBeVisible();
  expect(calls).toHaveLength(2);
  expect(calls[0]).toEqual(calls[1]);
  expect(privileged).toEqual([]);
  await expect(
    page.getByRole("link", { name: "Build", exact: true }),
  ).toHaveCount(0);
});
test("author immutable assets, launch frozen target, and observe real worker evidence", async ({
  page,
}) => {
  await login(page);
  await page.getByRole("link", { name: "Evaluate", exact: true }).click();
  await page.getByRole("link", { name: "Datasets", exact: true }).click();
  await page
    .locator("summary")
    .filter({ hasText: /^Create dataset$/ })
    .click();
  await page.getByLabel("Dataset name", { exact: true }).fill("Browser cases");
  await page
    .getByRole("button", { name: "Create dataset", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Create draft version", exact: true })
    .click();
  await page.getByLabel("Case key", { exact: true }).fill("paris");
  await page.getByRole("button", { name: "Add case", exact: true }).click();
  await expect(page.getByText("paris", { exact: true })).toBeVisible();
  await page
    .getByRole("button", { name: "Publish immutable version", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Add case", exact: true }),
  ).toHaveCount(0);
  await page.getByRole("link", { name: "Evaluators", exact: true }).click();
  await page
    .locator("summary")
    .filter({ hasText: /^Create evaluator$/ })
    .click();
  await page
    .getByLabel("Evaluator name", { exact: true })
    .fill("Browser exact evaluator");
  await page
    .getByRole("button", { name: "Create evaluator", exact: true })
    .click();
  await page.getByLabel("Metric key", { exact: true }).fill("browser_quality");
  await page
    .getByRole("button", { name: "Publish evaluator version", exact: true })
    .click();
  await expect(
    page.getByText("Immutable evaluator detail - v1", { exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Suites", exact: true }).click();
  await page
    .locator("summary")
    .filter({ hasText: /^Create suite$/ })
    .click();
  await page.getByLabel("Suite name", { exact: true }).fill("Browser suite");
  await page.getByRole("button", { name: "Create suite", exact: true }).click();
  await page.getByRole("checkbox", { name: /browser_quality v1/ }).check();
  await page
    .getByRole("button", { name: "Publish suite version", exact: true })
    .click();
  await expect(
    page.getByText("Version 1 - VISIBLE", { exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Launch", exact: true }).click();
  await page
    .getByLabel("Agent", { exact: true })
    .selectOption({ label: "Browser runtime fixture" });
  await page
    .getByLabel("Target version", { exact: true })
    .selectOption({ label: "Version 1 - DEV_READY - frozen" });
  await page
    .getByLabel("Dataset version", { exact: true })
    .selectOption({ label: "Browser cases v1 - DEVELOPMENT - VISIBLE" });
  await page
    .getByLabel("Suite version", { exact: true })
    .selectOption({ label: "Browser suite v1 - VISIBLE" });
  await page
    .getByRole("button", { name: "Submit frozen evaluation", exact: true })
    .click();
  await expect(
    page.getByText("COMPLETED", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    page.getByText("browser_quality", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText(/n=1 - MEAN/).first()).toBeVisible();
  await expect(
    page.getByText(
      /Reported cases: 1; materialized: 1; completed: 1; failed: 0/,
    ),
  ).toBeVisible();
  const receipt = page.url();
  await page.reload();
  await expect(
    page.getByText("COMPLETED", { exact: true }).first(),
  ).toBeVisible();
  expect(page.url()).toBe(receipt);
  await page.screenshot({
    path: test.info().outputPath("evaluation-completed.png"),
    fullPage: true,
  });
});

test("restricted certification removes hidden data from real network responses and DOM", async ({
  page,
  request,
}) => {
  const headers = { Authorization: "Bearer admin" };
  async function post(path: string, data?: unknown) {
    const response = await request.post(api + path, { headers, data });
    expect(response.ok()).toBe(true);
    return response.json();
  }
  const agents = await (await request.get(api + "/agents", { headers })).json();
  const versions = await (
    await request.get(api + "/agents/" + agents[0].id + "/versions", {
      headers,
    })
  ).json();
  const dataset = await post("/evaluation-datasets", {
    name: "HIDDEN-SECRET-DATASET",
    purpose: "CERTIFICATION",
    visibility: "HIDDEN",
  });
  let dv = await post("/evaluation-datasets/" + dataset.id + "/versions");
  await post("/dataset-versions/" + dv.id + "/cases", {
    cases: [
      {
        case_key: "HIDDEN-SECRET-CASE",
        input: { fixture_output: "HIDDEN-SECRET-PAYLOAD" },
        reference: { expected: "HIDDEN-SECRET-PAYLOAD" },
      },
    ],
  });
  dv = await post("/dataset-versions/" + dv.id + "/publish");
  const evaluator = await post("/evaluators", {
    name: "HIDDEN-SECRET-EVALUATOR",
  });
  const ev = await post("/evaluators/" + evaluator.id + "/versions", {
    metric_key: "hidden_quality",
    family: "DETERMINISTIC",
    adapter_key: "deterministic.exact_output.v1",
    requires_reference: true,
    visibility: "HIDDEN",
  });
  const suite = await post("/evaluation-suites", {
    name: "HIDDEN-SECRET-SUITE",
  });
  const sv = await post("/evaluation-suites/" + suite.id + "/versions", {
    evaluator_version_ids: [ev.id],
  });
  const receipt = await request.post(api + "/evaluation-runs", {
    headers: { ...headers, "Idempotency-Key": "browser-hidden-cert" },
    data: {
      target_version_id: versions[0].id,
      dataset_version_id: dv.id,
      suite_version_id: sv.id,
    },
  });
  expect(receipt.ok()).toBe(true);
  const run = await receipt.json();
  const bodies: Promise<string>[] = [];
  page.on("response", (r) => {
    if (r.url().startsWith(api)) bodies.push(r.text().catch(() => ""));
  });
  await login(page, "Browser owner");
  await page.goto("/evaluate/runs/" + run.id);
  await expect(
    page.getByText(/Restricted certification summary/),
  ).toBeVisible();
  await expect(page.getByText("Case results", { exact: true })).toHaveCount(0);
  expect(await page.locator("body").innerText()).not.toContain("HIDDEN-SECRET");
  expect((await Promise.all(bodies)).join("")).not.toContain("HIDDEN-SECRET");
  const summary = await (
    await request.get(api + "/evaluation-runs/" + run.id, {
      headers: { Authorization: "Bearer owner" },
    })
  ).json();
  expect(summary.certification_summary).toBe("RESTRICTED");
  expect(summary).not.toHaveProperty("total_cases");
  expect(summary).not.toHaveProperty("dataset_version_id");
});

test("late submit and read responses cannot cross an identity switch", async ({
  page,
  request,
}) => {
  await login(page);
  let enterSubmit!: () => void, releaseSubmit!: () => void;
  const submitted = new Promise<void>((r) => (enterSubmit = r)),
    continueSubmit = new Promise<void>((r) => (releaseSubmit = r));
  let oldId = "";
  await page.route(api + "/runtime/requests", async (route) => {
    if (
      route.request().method() !== "POST" ||
      route.request().headers().authorization !== "Bearer admin"
    )
      return route.continue();
    const response = await route.fetch();
    oldId = (await response.json()).id;
    enterSubmit();
    await continueSubmit;
    await route.fulfill({ response });
  });
  await page.getByRole("link", { name: "Run", exact: true }).click();
  await page.getByLabel("Query", { exact: true }).fill("Hello");
  await page
    .getByRole("button", { name: "Submit request", exact: true })
    .click();
  await submitted;
  await page.getByRole("button", { name: "Switch", exact: true }).click();
  await page.getByRole("button", { name: /Browser consumer/ }).click();
  releaseSubmit();
  await expect(
    page.getByRole("heading", { name: "Run a request" }),
  ).toBeVisible();
  expect(page.url()).not.toContain(oldId);
  expect(await page.locator("body").innerText()).not.toContain(oldId);
  await expect(page.getByLabel("Query", { exact: true })).toHaveValue("");
  await page.unroute(api + "/runtime/requests");
  await page.getByRole("button", { name: "Switch", exact: true }).click();
  await page.getByRole("button", { name: /Browser admin/ }).click();
  let enterRead!: () => void, releaseRead!: () => void;
  const reading = new Promise<void>((r) => (enterRead = r)),
    continueRead = new Promise<void>((r) => (releaseRead = r));
  await page.route(api + "/runtime/requests/" + oldId, async (route) => {
    if (route.request().headers().authorization !== "Bearer admin")
      return route.continue();
    const response = await route.fetch();
    enterRead();
    await continueRead;
    await route.fulfill({ response });
  });
  await page.goto("/run/" + oldId);
  await reading;
  await page.getByRole("button", { name: "Switch", exact: true }).click();
  await page.getByRole("button", { name: /Browser consumer/ }).click();
  releaseRead();
  await expect(page.getByRole("alert")).toContainText("Resource not found");
  await expect(
    page.getByRole("heading", { name: "Runtime result" }),
  ).toHaveCount(0);
});
test("fresh owner can create the first agent without unauthorized list reads", async ({
  page,
}) => {
  const reads: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "GET" && new URL(r.url()).pathname === "/agents")
      reads.push(r.url());
  });
  await login(page, "Browser fresh owner");
  await expect(
    page.getByRole("button", { name: "New agent", exact: true }),
  ).toBeVisible();
  expect(reads).toEqual([]);
  await page.getByRole("button", { name: "New agent", exact: true }).click();
  await page.getByLabel("Name", { exact: true }).fill("First owned agent");
  await page.getByRole("button", { name: "Create", exact: true }).click();
  await expect(
    page.getByRole("link", { name: /First owned agent/ }),
  ).toBeVisible();
});

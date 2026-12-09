// Offline browser regression using the real FastAPI routes, scripted characters and Chromium.
// Install Playwright and its Chromium, then run with the repo's Python environment:
// PRETEXT_TEST_PYTHON=.venv/bin/python node tests/test_v2_interview_events.cjs
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const path = require("node:path");
const {createInterface} = require("node:readline");
const {chromium} = require("playwright");
const walkthrough = require("./fixtures/v2/walkthrough.json");

const origin = "http://pretext.test";
const sessions = "/api/v2/sessions";
const note = "Check the sequence <before> drawing a conclusion.";
const transcript = String.raw`
import base64
import json
import sys

from fastapi.testclient import TestClient
from app import app

with TestClient(app) as client:
    for line in sys.stdin:
        request = json.loads(line)
        response = client.request(
            request["method"], request["path"], content=request["body"],
            headers={"Content-Type": "application/json"},
        )
        print(json.dumps({
            "id": request["id"],
            "status": response.status_code,
            "contentType": response.headers.get("Content-Type", ""),
            "body": base64.b64encode(response.content).decode("ascii"),
        }), flush=True)
`;

function transport() {
  const process = require("node:process");
  const child = spawn(process.env.PRETEXT_TEST_PYTHON ?? "python", ["-c", transcript], {
    cwd: path.join(__dirname, ".."),
    env: {...process.env, PRETEXT_V2_LIVE_CHARACTERS: "0", PRETEXT_V2_LIVE_GENERATION: "0"},
    stdio: ["pipe", "pipe", "inherit"],
  });
  const pending = new Map();
  let requestId = 0;
  const reader = createInterface({input: child.stdout});
  reader.on("line", line => {
    const result = JSON.parse(line);
    const request = pending.get(result.id);
    if (!request) return;
    pending.delete(result.id);
    request.resolve({...result, body: Buffer.from(result.body, "base64")});
  });
  function terminate(error) {
    for (const {reject} of pending.values()) reject(error);
    pending.clear();
  }
  child.on("error", terminate);
  child.on("exit", code => terminate(Error("Offline API process exited: " + code)));
  return {
    request(method, urlPath, body = null) {
      const id = ++requestId;
      return new Promise((resolve, reject) => {
        if (!child.stdin.writable) return reject(Error("Offline API process is unavailable"));
        pending.set(id, {resolve, reject});
        child.stdin.write(JSON.stringify({id, method, path: urlPath, body}) + "\n");
      });
    },
    close() {
      reader.close();
      child.stdin.end();
    },
  };
}

async function run(browser, viewport, api) {
  const page = await browser.newPage({viewport});
  page.setDefaultTimeout(8000);
  const frontendErrors = [];
  const eventCalls = [];
  let session;
  let rejectNextResponse = false;
  let delayNextResponse = false;
  let release;
  page.on("pageerror", error => frontendErrors.push(error.message));
  const request = (method, endpoint = "", body) =>
    api.request(method, session + endpoint, body ? JSON.stringify(body) : null);
  const json = async (...args) => {
    const result = await request(...args);
    assert.ok(result.status < 400, result.body.toString());
    return JSON.parse(result.body.toString());
  };

  await page.route("**/*", async route => {
    const incoming = route.request();
    const url = new URL(incoming.url());
    if (url.origin !== origin) return route.abort();
    if (url.pathname === sessions && incoming.method() === "POST") {
      const started = await api.request("POST", sessions);
      assert.equal(started.status, 200);
      session = sessions + "/" + JSON.parse(started.body.toString()).session_id;
      for (const [action, body] of walkthrough) {
        if (action === "events/respond" && body.event_id === "copy_doubt") break;
        if (action !== "events/respond") await json("POST", "/" + action, body);
      }
      return route.fulfill({json: await json("POST", "/casebook", {
        pinned_ids: ["call_slip", "collector_crane"], notes: {call_slip: note}, links: [],
      })});
    }
    if (url.pathname.endsWith("/events/respond")) {
      eventCalls.push(incoming.postDataJSON());
      if (rejectNextResponse) {
        rejectNextResponse = false;
        return route.abort("failed");
      }
      if (delayNextResponse) {
        delayNextResponse = false;
        await new Promise(resolve => {
          const timer = setTimeout(resolve, 2500);
          release = () => { clearTimeout(timer); resolve(); };
        });
      }
    }
    return route.fulfill(await api.request(incoming.method(), url.pathname, incoming.postData()));
  });

  const button = (label, layer = page) => layer.getByRole("button", {name: label, exact: true});
  const feedback = id => page.locator("#vi-event-feedback-" + id);
  const copy = page.locator(".vi-event").filter({has: feedback("copy_doubt")});
  const player = page.locator(".vi-event").filter({has: feedback("envelope_doubt")});

  async function submit(action, status) {
    const reply = page.waitForResponse(response => response.url().endsWith("/events/respond"));
    await action.click();
    assert.equal((await reply).status(), status);
    await page.locator("#panel:not([inert])").waitFor();
  }

  try {
    await page.goto(origin);
    await button("Start investigation").click();
    await button("Interview").click();
    await page.locator(".vi-portrait").evaluate(image => image.decode());
    const baseline = await json("GET");
    const notebook = page.locator(".vi-notebook");
    const mobile = viewport.width < 800;
    assert.equal(await notebook.evaluate(element => element.open), !mobile);
    if (mobile) await notebook.locator(":scope > summary").click();
    const pinned = notebook.locator("ol .vi-book-record");
    const callSlip = baseline.evidence.find(item => item.id === "call_slip");
    const witness = baseline.characters.find(person => person.id === "collector").name;
    assert.deepEqual(await pinned.locator(".vi-book-title").allTextContents(), [
      "Evidence · " + callSlip.title, "Statement · " + witness,
    ]);
    assert.equal(await notebook.locator(".vi-book-note").textContent(), "Your note · " + note);
    await pinned.first().locator("summary").click();
    assert.equal(await pinned.first().locator(".vi-book-copy").textContent(), callSlip.text);
    await button("Casebook").click();
    await button("Interview").click();
    assert.equal(await notebook.evaluate(element => element.open), true);
    assert.equal(await pinned.first().evaluate(element => element.open), true);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    const sidebarBounds = await page.locator(".vi-sidebar").boundingBox();
    const conversationBounds = await page.locator(".vi-conversation").boundingBox();
    if (mobile) assert.ok(sidebarBounds.y < conversationBounds.y);
    else assert.ok(sidebarBounds.x < conversationBounds.x);

    await copy.getByText("Cite recorded references", {exact: true}).click();
    await copy.getByRole("checkbox", {name: "Evidence · " + callSlip.title, exact: true}).check();
    const challenge = button("Challenge with references", copy);
    delayNextResponse = true;
    const reply = page.waitForResponse(response => response.url().endsWith("/events/respond"));
    await challenge.click();
    await feedback("copy_doubt").filter({hasText: "Submitting your response"}).waitFor({state: "visible"});
    assert.ok(await challenge.isDisabled());
    await challenge.evaluate(control => control.dispatchEvent(new MouseEvent("click", {bubbles: true})));
    assert.equal(eventCalls.length, 1);
    for (let attempt = 0; !release && attempt < 20; attempt++) {
      await new Promise(resolve => setTimeout(resolve, 10));
    }
    assert.ok(release);
    release();
    assert.equal((await reply).status(), 400);
    await feedback("copy_doubt").filter({hasText: "Insufficient references"}).waitFor({state: "visible"});
    assert.deepEqual(eventCalls[0].cited_ids, ["call_slip"]);
    const unchanged = await json("GET");
    assert.deepEqual(unchanged.events, baseline.events);
    assert.deepEqual(unchanged.progress, baseline.progress);

    await submit(button("Defer", copy), 200);
    assert.match(await feedback("copy_doubt").textContent(), /Set aside/);
    await player.getByText("Your personal alibi", {exact: true}).click();
    await submit(button("Offer personal alibi", player), 200);
    assert.match(await feedback("envelope_doubt").textContent(), /alibi was entered/);
    assert.ok((await json("GET")).events.find(event => event.id === "envelope_doubt").response);

    const sightline = baseline.evidence.find(item => item.id === "passage_plan").title;
    await copy.getByRole("checkbox", {name: "Evidence · " + sightline, exact: true}).check();
    const statement = baseline.claims.find(item => item.id === "collector_crane");
    await copy.getByRole("checkbox", {name: "Statement · " + witness + " · " + statement.text, exact: true}).check();
    const beforeRetry = await json("GET");
    rejectNextResponse = true;
    await challenge.click();
    await button("Retry response", copy).waitFor();
    assert.match(await feedback("copy_doubt").textContent(), /could not be recorded/);
    assert.deepEqual((await json("GET")).events, beforeRetry.events);
    assert.equal(await copy.getByRole("checkbox", {checked: true}).count(), 3);

    await submit(button("Retry response", copy), 200);
    assert.match(await feedback("copy_doubt").textContent(), /Challenge accepted/);
    assert.ok(await feedback("copy_doubt").isVisible());
    const finished = await json("GET");
    assert.deepEqual(new Set(eventCalls.at(-1).cited_ids), new Set(["call_slip", "passage_plan", "collector_crane"]));
    assert.equal(finished.events.find(event => event.id === "copy_doubt").status, "answered");
    assert.deepEqual(finished.casebook, baseline.casebook);
    assert.equal(finished.progress.actions, baseline.progress.actions + 3);
    assert.equal(eventCalls.length, 5);
    assert.deepEqual(frontendErrors, []);
    console.log(`Passed real offline interview events at ${viewport.width} × ${viewport.height}`);
  } finally {
    await page.close();
  }
}

(async () => {
  const api = transport();
  try {
    for (const viewport of [{width: 1440, height: 900}, {width: 390, height: 844}]) {
      const browser = await chromium.launch({args: ["--single-process", "--no-zygote", "--disable-gpu"]});
      try {
        await run(browser, viewport, api);
      } finally {
        await browser.close();
      }
    }
  } finally {
    api.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});

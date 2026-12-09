// Optional offline browser regression. Install Playwright and its Chromium, then run:
// node tests/test_v2_interview_ui.cjs
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {chromium} = require("playwright");

const frontend = path.join(__dirname, "../frontend");
const fixtures = require("./fixtures/v2/public_views.json");
const mime = new Map([
  [".html", "text/html"], [".js", "text/javascript"], [".css", "text/css"], [".svg", "image/svg+xml"],
]);
const origin = "http://pretext.test";

async function play(browser, viewport) {
  const page = await browser.newPage({viewport});
  page.setDefaultTimeout(7000);
  const observed = [];
  const errors = [];
  const turns = [];
  const eventActions = [];
  const untrusted = '<svg onload="globalThis.injection = true">';
  let view;
  let reply;
  let release;
  let rejectAlibi = true;
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) {
      observed.push(url.origin);
      return route.abort();
    }
    if (url.pathname === "/api/v2/sessions") {
      view = structuredClone(fixtures.midgame.view);
      view.events[0].status = "pending";
      view.events.push({...view.events[0], id: "other_guest", target_id: view.characters[1].id});
      return route.fulfill({json: view});
    }
    if (url.pathname.startsWith("/api/v2/sessions/activity/")) {
      return route.fulfill({json: {launch_id: "mock-launch", events: []}});
    }
    if (url.pathname === "/api/v2/sessions/generated") {
      return route.fulfill({json: {...fixtures.opening, session_id: "generated-example", source: "generated",
        trace: [{role: "critic", event: "timeout"}]}});
    }
    if (url.pathname.endsWith("/interrogate")) {
      turns.push(request.postDataJSON());
      const gate = new Promise(resolve => { release = resolve; });
      await gate;
      if (!reply) return route.fulfill({status: 502, json: {detail: "The witness could not answer. Try again."}});
      view = {...view, history: [...view.history, reply]};
      return route.fulfill({json: {turn: reply, view}});
    }
    if (url.pathname.endsWith("/events/respond")) {
      const payload = request.postDataJSON();
      eventActions.push(payload);
      if (payload.use_personal_alibi && rejectAlibi) {
        rejectAlibi = false;
        return route.fulfill({status: 400, json: {detail: "Your personal alibi does not answer this claim."}});
      }
      view = {...view, events: view.events.map(event => {
        if (event.id !== payload.event_id) return event;
        if (payload.action === "dismiss") return {...event, status: "dismissed"};
        if (payload.action === "defer") return {...event, status: "deferred"};
        return {...event, status: "answered", response: view.player_alibi};
      })};
      return route.fulfill({json: view});
    }
    const file = url.pathname === "/" ? "v2.html" : url.pathname.replace(/^\/static\//, "");
    const body = await fs.readFile(path.join(frontend, file));
    return route.fulfill({
      body: file === "v2.html" ? body.toString().replace("<!-- playtest options -->",
        '<option value="generated">Live generation</option>') : body,
      contentType: mime.get(path.extname(file)),
    });
  });

  try {
    await page.goto(origin);
    const button = label => page.getByRole("button", {name: label, exact: true});
    const closed = () => page.locator("#panel").evaluate(async (panel, game) => {
      const {renderInterviewView} = await import("/static/v2-interview.js");
      renderInterviewView(panel, {...game, result: {correct: true}}, () => {
        throw Error("Closed case attempted a write");
      });
    }, view);
    await button("Start investigation").click();
    await button("Interview").click();
    await page.locator(".vi-portrait").evaluate(img => img.decode());
    const scene = page.locator(".vi-scene");
    assert.ok((await scene.boundingBox()).width >= 250);
    assert.equal(await page.locator(".vi-character").count(), 4);
    if (process.env.INTERVIEW_SMOKE_SCREENSHOTS) {
      await page.screenshot({path: path.join(process.env.INTERVIEW_SMOKE_SCREENSHOTS, `interview-${viewport.width}.png`), fullPage: true});
    }
    for (const person of view.characters) {
      await page.locator("#vi-pick-" + person.id).click();
      assert.equal(await page.locator(".vi-name").textContent(), person.name);
      assert.ok((await page.locator(".vi-portrait").getAttribute("src")).endsWith(`v2-${person.id}.svg`));
      await page.locator(".vi-portrait").evaluate(img => img.decode());
    }
    const person = view.characters.find(item => item.id === fixtures.midgame.turn.suspect_id);
    await page.locator("#vi-pick-" + person.id).click();
    assert.equal(await page.locator(".vi-reply").textContent(), fixtures.midgame.turn.reply);
    assert.equal(await page.locator(".vi-encounter").getAttribute("data-attitude"), fixtures.midgame.turn.attitude);

    const accusation = page.locator(".vi-event-player");
    assert.equal(await accusation.locator("h4").textContent(), `${view.characters.find(item => item.id === view.events[0].actor_id).name} accuses you`);
    assert.equal(await accusation.locator("blockquote").first().textContent(), view.events[0].claim);
    assert.match(await accusation.textContent(), /claim · unverified/);
    assert.equal(await accusation.getByRole("button", {name: "Defend with references"}).isDisabled(), true);
    assert.equal(await page.locator(".vi-event").nth(1).getByText("Your personal alibi").count(), 0);

    async function sendEvent(control, expectedStatus) {
      const response = page.waitForResponse(r => r.url().endsWith("/events/respond"));
      await control.click();
      assert.equal((await response).status(), expectedStatus);
      await page.locator("#panel:not([inert])").waitFor();
    }
    await sendEvent(accusation.getByRole("button", {name: "Defer", exact: true}), 200);
    assert.equal(eventActions.at(-1).action, "defer");
    assert.equal(await accusation.locator(".vi-event-status").textContent(), "Set aside");
    await accusation.getByText("Your personal alibi", {exact: true}).click();
    assert.equal(await accusation.locator(".vi-alibi blockquote").textContent(), view.player_alibi);
    await sendEvent(accusation.getByRole("button", {name: "Offer personal alibi"}), 400);
    assert.match(await page.locator("#notice").textContent(), /does not answer/);
    assert.equal(await accusation.locator(".vi-event-status").textContent(), "Set aside");
    await sendEvent(accusation.getByRole("button", {name: "Offer personal alibi"}), 200);
    assert.deepEqual(eventActions.at(-1), {
      event_id: fixtures.midgame.view.events[0].id, action: "defend", use_personal_alibi: true, cited_ids: [],
    });
    assert.equal(await accusation.count(), 0);
    const other = page.locator(".vi-event").first();
    await other.getByText("Cite recorded references", {exact: true}).click();
    await other.getByRole("checkbox").first().check();
    await sendEvent(other.getByRole("button", {name: "Challenge with references"}), 200);
    assert.equal(eventActions.at(-1).action, "challenge");
    assert.deepEqual(eventActions.at(-1).cited_ids, [view.evidence[0].id]);
    assert.ok(await page.getByText("Resolved accusations (2)", {exact: true}).isVisible());
    assert.ok(await page.getByText("Response on record", {exact: true}).first().isVisible());

    await page.getByText("Present evidence", {exact: true}).click();
    await page.getByText("Present a recorded statement", {exact: true}).click();
    await page.getByRole("checkbox", {name: `Evidence · ${view.evidence[0].title}`, exact: true}).last().check();
    await page.locator(".vi-interview-form").getByRole("checkbox", {name: /^Statement/}).first().check();
    const textbox = page.getByRole("textbox", {name: "Your question"});
    await textbox.fill(untrusted);
    const confront = button("Confront with selected references");
    async function sendTurn(nextReply, expectedStatus) {
      reply = nextReply;
      release = null;
      const response = page.waitForResponse(r => r.url().endsWith("/interrogate"));
      await confront.click();
      await page.waitForFunction(() => document.querySelector(".vi-status")?.textContent.startsWith("Waiting for"));
      assert.equal(await confront.isDisabled(), true);
      const count = turns.length;
      await page.locator(".vi-interview-form").evaluate(form => form.dispatchEvent(new Event("submit", {cancelable: true})));
      assert.equal(turns.length, count);
      for (let attempts = 0; !release && attempts < 100; attempts++) {
        await new Promise(resolve => setTimeout(resolve, 10));
      }
      assert.ok(release, "The scripted interview received a request");
      if (expectedStatus === 502) {
        await page.getByText(/Live replies are checked before they are recorded/).waitFor();
      }
      release();
      assert.equal((await response).status(), expectedStatus);
      await page.locator("#panel:not([inert])").waitFor();
    }
    await sendTurn(null, 502);
    assert.equal(await page.locator(".vi-status").textContent(), "The witness could not answer. Try again.");
    assert.equal(await textbox.inputValue(), untrusted);
    assert.equal(await page.locator(".vi-interview-form input:checked").count(), 2);
    await sendTurn({
      sequence: 123, suspect_id: person.id, question: untrusted, reply: untrusted,
      attitude: "defensive", claim_ids: [],
    }, 200);
    assert.deepEqual(turns.at(-1), {
      suspect_id: person.id, question: untrusted, presented_evidence_ids: [view.evidence[0].id],
      presented_claim_ids: [view.claims[0].id],
    });
    assert.equal(await textbox.inputValue(), "");
    assert.equal(await page.locator(".vi-interview-form input:checked").count(), 0);
    assert.equal(await page.locator(".vi-reply").textContent(), untrusted);
    assert.equal(await page.evaluate(() => Boolean(globalThis.injection)), false);
    assert.equal(await page.locator(".vi-encounter").getAttribute("data-attitude"), "defensive");
    await page.getByText("Interview record (2)", {exact: true}).click();
    const chronological = await page.locator(".vi-history .vi-spoken").allTextContents();
    assert.deepEqual(chronological, [fixtures.midgame.turn.reply, untrusted]);
    await page.locator("#vi-pick-" + view.characters.find(item => item.id !== person.id).id).click();
    assert.ok(await page.getByText("Interview record (0)", {exact: true}).isVisible());
    await closed();
    assert.equal(await textbox.count(), 0);
    assert.ok(await page.getByText(/Case closed/).isVisible());
    await page.locator("#case-choice").selectOption("generated");
    await page.locator("#start").click();
    await page.getByRole("status").filter({hasText: "The advisory critic check timed out."}).waitFor();
    assert.ok(await button("Explore").isEnabled());
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(errors, []);
    assert.deepEqual(observed, []);
    console.log(`Passed interrogation browser smoke at ${viewport.width} × ${viewport.height}`);
  } finally {
    await page.close();
  }
}

(async () => {
  for (const viewport of [{width: 1440, height: 900}, {width: 390, height: 844}]) {
    const browser = await chromium.launch({
      args: ["--single-process", "--no-zygote", "--disable-gpu"],
    });
    try {
      await play(browser, viewport);
    } finally {
      await browser.close();
    }
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});

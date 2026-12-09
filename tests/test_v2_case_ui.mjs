// Offline browser regression against the shared shell and deterministic V2 router.
// Run from the repo root with Chrome remote debugging and uvicorn already running.
import assert from "node:assert/strict";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join} from "node:path";

const base = process.env.PRETEXT_UI_URL ?? "http://127.0.0.1:8874";
const chrome = process.env.PRETEXT_CHROME_URL ?? "http://127.0.0.1:9339";
const screenshots = process.env.PRETEXT_SCREENSHOTS;
const liveMock = process.env.PRETEXT_UI_LIVE_MOCK === "1";
const fixtureDir = "tests/fixtures/v2";
const walkthrough = JSON.parse(await readFile(join(fixtureDir, "walkthrough.json"), "utf8"));
const fixtures = JSON.parse(await readFile(join(fixtureDir, "public_views.json"), "utf8"));
const documentFormats = new Map([
  ["prop_display_case", "observation"],
  ["prop_opening_plate", "photograph"],
  ["prop_press_clipping", "clipping"],
  ["prop_replica_invoice", "receipt"],
  ["prop_buyer_wire", "letter"],
  ["prop_call_slip", "record"],
  ["prop_cue_sheet", "record"],
]);
const target = await (await fetch(chrome + "/json/new?about:blank", {method: "PUT"})).json();
const socket = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve, reject) => {
  socket.onopen = resolve;
  socket.onerror = reject;
});

const waiting = new Map();
const errors = [];
let sequence = 0;
socket.onmessage = ({data}) => {
  const packet = JSON.parse(data);
  if (packet.id) {
    const {resolve, reject, timer} = waiting.get(packet.id);
    clearTimeout(timer);
    waiting.delete(packet.id);
    if (packet.error) reject(new Error(packet.error.message));
    else resolve(packet.result);
  } else if (packet.method === "Runtime.exceptionThrown") {
    errors.push(packet.params.exceptionDetails.text);
  }
};

function cdp(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++sequence;
    const timer = setTimeout(() => {
      waiting.delete(id);
      reject(new Error("Chrome timed out on " + method));
    }, 15_000);
    waiting.set(id, {resolve, reject, timer});
    socket.send(JSON.stringify({id, method, params}));
  });
}

async function ui(run, ...args) {
  const expression = `(${run})(...${JSON.stringify(args)})`;
  const response = await cdp("Runtime.evaluate", {expression, returnByValue: true, awaitPromise: true});
  if (response.exceptionDetails) throw new Error(response.exceptionDetails.exception?.description);
  return response.result.value;
}

function until(selector) {
  return ui(async selector => {
    for (let attempt = 0; attempt < 150; attempt++) {
      if (document.querySelector(selector)) return;
      await new Promise(resolve => setTimeout(resolve, 25));
    }
    throw new Error("Timed out waiting for " + selector);
  }, selector);
}

function idle() {
  return until("#start:not(:disabled)");
}

async function click(selector) {
  await ui(selector => {
    const control = document.querySelector(selector);
    if (!control || control.disabled || control.closest("[inert]")) throw new Error("Unavailable " + selector);
    control.click();
  }, selector);
  await idle();
}

async function press(text, scope = "#panel") {
  await ui((text, scope) => {
    const control = [...document.querySelectorAll(scope + " button")]
      .find(button => button.textContent.trim() === text);
    if (!control || control.disabled) throw new Error("Unavailable " + text);
    control.click();
  }, text, scope);
  await idle();
}

function read(selector) {
  return ui(selector => document.querySelector(selector)?.textContent, selector);
}

async function screenshot(name, section = false) {
  if (!screenshots) return;
  await mkdir(screenshots, {recursive: true});
  await cdp("Page.bringToFront");
  await ui(async section => {
    await Promise.all([...document.images].map(image => image.decode().catch(() => {})));
    if (section) document.querySelector(".pretext-case").scrollIntoView();
    else window.scrollTo(0, 0);
  }, section);
  const {data} = await cdp("Page.captureScreenshot", {format: "jpeg", quality: 85, captureBeyondViewport: false});
  await writeFile(join(screenshots, `${name}.jpg`), Buffer.from(data, "base64"));
}

async function chooseProof(groups) {
  await ui(groups => {
    for (const [axis, ids] of Object.entries(groups)) {
      const list = document.getElementById("ac-proof-" + axis);
      list.open = true;
      for (const check of list.querySelectorAll("input[type=checkbox]")) {
        if (check.checked !== ids.includes(check.value)) check.click();
      }
    }
  }, groups);
}

async function chooseReferences(ids, scope) {
  await ui((ids, scope) => {
    const groups = [...document.querySelectorAll(`${scope} .vi-references`)];
    const lists = groups.length === 1 ? [[...latestView.evidence, ...latestView.claims]] :
      [latestView.evidence, latestView.claims];
    for (const [index, group] of groups.entries()) {
      group.open = true;
      for (const [offset, box] of [...group.querySelectorAll("input")].entries()) {
        if (box.checked !== ids.includes(lists[index][offset].id)) box.click();
      }
    }
  }, ids, scope);
}

async function question(text) {
  await ui(text => {
    const input = document.querySelector("#vi-question");
    input.value = text;
    input.dispatchEvent(new Event("input"));
  }, text);
}

async function explicitPresentation() {
  await click("#start");
  for (const id of ["replica_invoice", "opening_plate"]) {
    await click("#prop_" + id);
    await click("#ac-examine");
  }
  await click("#tab-interview");
  await click("#vi-pick-curator");
  await question("Who commissioned the glass replica?");
  await chooseReferences(["replica_invoice"], ".vi-interview-form");
  await press("Ask without references");
  assert.deepEqual(await ui(() => writes.at(-1).body.presented_evidence_ids), []);
  assert.deepEqual(await ui(() => latestView.claims), []);
  await question("Who commissioned the glass replica?");
  await chooseReferences(["opening_plate"], ".vi-interview-form");
  await press("Confront with selected references");
  assert.deepEqual(await ui(() => latestView.claims), []);
  await question("Who had access to the replica?");
  await chooseReferences(["replica_invoice"], ".vi-interview-form");
  await press("Confront with selected references");
  assert.deepEqual(await ui(() => writes.at(-1).body.presented_evidence_ids), ["replica_invoice"]);
  assert.deepEqual(await ui(() => latestView.claims.map(claim => claim.id)), ["curator_copy"]);
}

async function interviewFailures() {
  const timeout = "Could you tell me what you did for the Lorn Estate?";
  await click("#tab-interview");
  await click("#vi-pick-butler");
  await question("Did you steal the ruby?");
  await press("Ask without references");
  assert.equal(await read(".vi-status"), "Scripted recovery recorded. Send the question again to retry the live reply.");
  assert.equal(await read(".vi-dialogue .vi-mode"), "Scripted recovery");
  assert.equal(await ui(() => writes.at(-1).status), 200);
  assert.equal(await read(".vi-transcript summary"), "Interview record (1)");
  assert.doesNotMatch(await read("#panel"), /Yes, I stole the ruby/);
  assert.equal(await ui(() => document.querySelector("#vi-question").value), "Did you steal the ruby?");
  await question(timeout);
  await press("Ask without references");
  assert.equal(await ui(() => writes.at(-1).status), 200);
  assert.equal(await read(".vi-status"), "Scripted recovery recorded. Send the question again to retry the live reply.");
  assert.equal(await read(".vi-dialogue .vi-mode"), "Scripted recovery");
  assert.equal(await read(".vi-transcript summary"), "Interview record (2)");
  assert.deepEqual(await ui(() => latestView.history.at(-1).claim_ids), []);
  assert.match(await read(".vi-room"), /I’m Martin Fenn, the butler here at Lorn/);
  assert.equal(await ui(async () => {
    const response = await realFetch("/api/v2/sessions/activity/session", {
      headers: {"X-Alibi-Activity-Session": latestView.session_id},
    });
    const {events} = await response.json();
    return events.some(event => event.stage === "suspect" && event.status === "timeout" &&
      event.kind === "mock" && event.details?.timeout_at === "provider");
  }), true);
  assert.equal(await ui(() => document.querySelector("#vi-question").value), timeout);
  await press("Ask without references");
  assert.equal(await ui(() => writes.at(-1).status), 200);
  assert.match(await read(".vi-room"), /I drove guests to the landing/);
  assert.equal(await read(".vi-transcript summary"), "Interview record (3)");
  assert.equal(await read(".vi-dialogue .vi-mode"), "Unverified dialogue");
  assert.equal(await ui(() => latestView.history.at(-1).provenance), "generated_unverified");
  await click("#vi-pick-curator");
  assert.equal(await read(".vi-transcript summary"), "Interview record (0)");
  await click("#vi-pick-butler");
  assert.equal(await read(".vi-transcript summary"), "Interview record (3)");
}

async function bookRoundTrip() {
  await click("#tab-casebook");
  await click("#ac-pin");
  await ui(() => {
    const note = document.querySelector("#ac-note");
    note.value = "Before the first bell. Compare the clasp in the photograph.";
    note.dispatchEvent(new Event("input"));
  });
  await click("#ac-save-note");
  await ui(() => {
    document.querySelector("#ac-connect").selectedIndex = 1;
  });
  await press("Add connection");
  assert.match(await read(".ac-connection"), /Lantern cue sheet|Opening photograph/);
  await click("#ac-linked");
  assert.equal(await ui(() => document.querySelectorAll(".ac-record-list li").length), 2);
  await click("#ac-unorganized");
  assert.doesNotMatch(await read(".ac-book-index"), /Display cabinet/);
  await click("#ac-all-records");
  await ui(() => { document.querySelector("#ac-book-search").value = "Compare the clasp"; });
  await press("Search", ".ac-book-search");
  assert.equal(await ui(() => document.querySelectorAll(".ac-record-list li").length), 1);
  assert.match(await read(".ac-record-list"), /Display cabinet/);
  await press("Clear search", ".ac-book-search");
  await ui(() => document.querySelectorAll(".ac-record-list button")[1].click());
  await click("#ac-pin");
  await ui(() => document.querySelector(".ac-record-list:last-child button").click());
  await click("#ac-pin");
  await click("#ac-timeline");
  await ui(() => document.querySelectorAll(".ac-timeline-list button")[1].click());
  await click("#ac-earlier");
  assert.match(await read(".ac-timeline-list li:first-child"), /Lantern cue sheet|Opening photograph/);
  await click("#tab-interview");
  await click("#tab-casebook");
  assert.match(await read(".ac-timeline-list li:first-child"), /Lantern cue sheet|Opening photograph/);
  assert.match(await read(".ac-timeline-list"), /Compare the clasp/);
}

async function play({wrong = false, mobile = false} = {}) {
  await cdp("Emulation.setDeviceMetricsOverride", {
    width: mobile ? 390 : 1360, height: mobile ? 844 : 1120, deviceScaleFactor: 1, mobile,
  });
  await cdp("Page.navigate", {url: base + "/"});
  await ui(async () => {
    for (let attempt = 0; attempt < 150; attempt++) {
      if (document.querySelector("#start")?.onclick) return;
      await new Promise(resolve => setTimeout(resolve, 25));
    }
    throw new Error("Investigation shell did not initialize");
  });
  await idle();
  assert.equal(await ui(() => document.title), "Pretext · The Lorn Estate");
  assert.equal(await read("header h1"), "Pretext");
  await ui(() => document.querySelector("#panel .room-art").decode());
  assert.equal(await ui(() => document.querySelector("#case-choice").value), "reference");
  assert.equal(await ui(() => document.querySelector("#case-choice option:checked").textContent),
    "The Queen's Fare · authored investigation");
  await explicitPresentation();
  await ui(() => { writes.length = 0; });
  await click("#start");
  await until("#ac-room-title");
  await until("link#pretext-case-styles");
  await ui(async () => {
    const styles = document.querySelector("#pretext-case-styles");
    if (styles.sheet) return;
    await new Promise(resolve => styles.addEventListener("load", resolve, {once: true}));
  });
  assert.match(await read("#investigation > p"), /\n\n/);
  assert.equal(await read("#investigation > h2"), "The Queen’s Fare");
  assert.match(await read("#investigation > small"), /The Queen's Fare · authored investigation/);
  assert.equal(await ui(() => getComputedStyle(document.querySelector("#investigation > p")).whiteSpace), "pre-line");
  assert.equal(await ui(() => document.querySelectorAll(".ac-rooms button").length), fixtures.opening.rooms.length);
  assert.equal(await read("#ac-inspection-title"), "Look closer");
  assert.equal(await ui(() => latestView.interview_mode), liveMock ? "agent" : "scripted");
  assert.equal(await ui(() => latestView.director_mode), liveMock ? "agent" : "scripted");
  assert.equal(await ui(() => writes.filter(({name}) => name === "inspect").length), 0);
  assert.doesNotMatch(await read("#panel"), /gold-coloured/);
  if (!mobile) await screenshot("01-exhibition-gallery");
  else {
    assert.equal(await ui(() => document.documentElement.scrollWidth), 390);
    assert.equal(await ui(() => {
      const [x, y] = ["width", "height"].map(key => document.querySelector(".ac-hotspot").getBoundingClientRect()[key]);
      return x >= 44 && y >= 44;
    }), true);
    await screenshot("02-mobile-exploration", true);
  }
  if (liveMock && !mobile) await interviewFailures();

  let visited = 0;
  const examined = new Set();
  for (const [name, body] of walkthrough) {
    if (["move", "inspect", "unlock"].includes(name)) await click("#tab-explore");
    if (name === "move") {
      const before = await ui(() => writes.filter(({name}) => name === "inspect").length);
      await click("#room-" + body.room_id);
      assert.equal(await read("#ac-inspection-title"), "Look closer");
      assert.equal(await ui(() => writes.filter(({name}) => name === "inspect").length), before);
      visited++;
    }
    if (name === "inspect") {
      if (!await ui(() => Boolean(document.querySelector("#ac-examine"))) ||
          !await ui(id => document.getElementById(id)?.getAttribute("aria-expanded") === "true", body.object_id)) {
        // Smoke-test focus and the on-screen hit target on the opening prop.
        if (!mobile && body.object_id === walkthrough[0][1].object_id) {
          const hit = await ui(id => {
            const prop = document.getElementById(id);
            prop.focus();
            const rect = prop.getBoundingClientRect();
            return document.activeElement === prop &&
              document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2).closest("button") === prop;
          }, body.object_id);
          assert.equal(hit, true);
          await click("#" + body.object_id);
          assert.equal(await ui(() => document.activeElement.id), "ac-inspection-title");
          assert.doesNotMatch(await read("#ac-inspection"), /gold-coloured/);
        } else await click("#" + body.object_id);
      }
      await click("#ac-examine");
      examined.add(body.object_id);
      assert.match(await read(".ac-inspection .ac-label"), /Collected evidence/);
      const format = documentFormats.get(body.object_id);
      if (format) {
        const copy = `#ac-inspection .ac-evidence-copy--${format}`;
        await until(copy);
        assert.match(await read(`${copy} > p`), /\S/);
        if (body.object_id === "prop_replica_invoice") assert.match(await read(copy), /Mr E\. Saye/);
        if (body.object_id === "prop_call_slip") assert.match(await read(copy), /Miss Ida Lark/);
        if (!mobile && format === "clipping") await screenshot("09-newspaper-clipping", true);
      }
      if (!mobile && body.object_id === walkthrough[0][1].object_id) {
        await screenshot("08-evidence-inspection", true);
      }
    }
    if (name === "unlock") {
      const propId = walkthrough[walkthrough.findIndex(step => step[1] === body) + 1][1].object_id;
      await click("#" + propId);
      assert.equal(await ui(() => [...document.querySelectorAll(".ac-wheel input")].map(input => input.value).join("")), "");
      await click("#ac-lock-hint");
      assert.ok(await read(".ac-hint"));
      if (!mobile && !wrong) {
        await screenshot(body.puzzle_id === "recorder" ? "03-recorder-lock" : "04-study-safe");
      }
      await ui(() => {
        for (const wheel of document.querySelectorAll(".ac-wheel input")) wheel.value = "0";
      });
      await press("Try combination");
      assert.match(await read("#notice"), /does not fit/);
      assert.match(await read(".ac-inspection .ac-status"), /stayed shut/);
      // Turn the mechanisms by their actual buttons, including the wrap from 9 to 0 on the first wheel.
      await ui(code => {
        for (const [index, wheel] of [...document.querySelectorAll(".ac-wheel")].entries()) {
          const [advance, reverse] = wheel.querySelectorAll("button");
          if (index === 0) {
            reverse.click();
            if (wheel.querySelector("input").value !== "9") throw new Error("Wheel failed to wrap");
            advance.click();
          }
          for (let step = 0; step < Number(code[index]); step++) advance.click();
        }
      }, body.code);
      await press("Try combination");
      assert.equal(await read(".ac-inspection .ac-lock"), undefined);
      assert.equal(await read(".ac-inspection .ac-evidence-copy"), undefined);
    }
    if (name === "interrogate") {
      await click("#tab-interview");
      await click("#vi-pick-" + body.suspect_id);
      assert.equal(await ui(() => document.querySelector(".vi-character[aria-pressed=true]").id),
        `vi-pick-${body.suspect_id}`);
      assert.equal(await ui(async () => (await Promise.all([...document.images].map(image => image.decode()))).length), 5);
      if (mobile) assert.equal(await ui(() => document.documentElement.scrollWidth), 390);
      const previousTurns = await ui(() => document.querySelectorAll(".vi-turn").length);
      await question(body.question);
      const refs = [...body.presented_evidence_ids, ...body.presented_claim_ids];
      await chooseReferences(refs, ".vi-interview-form");
      await press(refs.length ? "Confront with selected references" : "Ask without references");
      assert.match(await read("#notice"), /recorded|challenge/);
      assert.equal(await ui(() => document.querySelectorAll(".vi-turn").length), previousTurns + 1);
      assert.equal(await read(".vi-turn:last-child .vi-questioned"), body.question);
      const posted = await ui(() => writes.at(-1).body);
      assert.deepEqual(posted.presented_evidence_ids.sort(), [...body.presented_evidence_ids].sort());
      assert.deepEqual(posted.presented_claim_ids.sort(), [...body.presented_claim_ids].sort());
    }
    if (name === "events/respond") {
      await click("#tab-interview");
      const player = body.event_id === "envelope_doubt";
      const scope = player ? ".vi-event-player" : ".vi-events > .vi-event:not(.vi-event-player)";
      assert.match(await read(`${scope} h4`), player ? /accuses you/ : /accuses Edwin/);
      assert.match(await read(scope), /Guest claim · unverified/);
      if (body.action === "defer") {
        await chooseReferences(["display_case"], scope);
        await press("Challenge with references", scope);
        assert.equal(await ui(() => writes.at(-1).status), 400);
        assert.match(await read(`${scope} .vi-event-status`), /Awaiting response/);
        await press("Defer", scope);
        assert.match(await read(`${scope} .vi-event-status`), /Set aside/);
      } else if (body.action === "defend" && mobile) {
        await click(`${scope} .vi-alibi summary`);
        await press("Offer personal alibi", scope);
        assert.equal(await ui(() => writes.at(-1).body.use_personal_alibi), true);
      } else {
        await chooseReferences(body.cited_ids, scope);
        await press(body.action === "defend" ? "Defend with references" : "Challenge with references", scope);
        const posted = await ui(() => writes.at(-1).body);
        assert.deepEqual(posted.cited_ids.sort(), [...body.cited_ids].sort());
      }
      assert.equal(await ui(() => writes.at(-1).status), 200);
      if (body.action !== "defer") assert.match(await read(".vi-event-archive"), /Answered/);
    }
    if (name !== "accuse" || body.confirmed) continue;
    assert.equal(visited, 4);
    await click("#tab-explore");
    for (const prop of fixtures.opening.objects.filter(item => !examined.has(item.id))) {
      await click("#room-" + prop.room_id);
      await click("#" + prop.id);
      await click("#ac-examine");
      assert.equal(await read("#ac-inspection-title"), prop.name);
    }
    await bookRoundTrip();
    await click("#ac-all-records");
    await ui(() => [...document.querySelectorAll(".ac-record-list button")]
      .find(item => item.textContent.startsWith("Opening photograph")).click());
    await until(".ac-book-page .ac-evidence-copy--photograph");
    await click("#ac-timeline");
    if (!mobile) await screenshot("05-casebook-timeline");
    assert.match(await ui(() => writes.filter(({name}) => name === "casebook").at(-1).body.notes &&
      Object.values(writes.filter(({name}) => name === "casebook").at(-1).body.notes)[0]), /first bell/);

    await click("#tab-accusation");
    await ui((body, wrong) => {
      for (const key of ["suspect_id", "method_id", "motive_id"]) {
        const select = document.getElementById("ac-" + key);
        select.value = wrong && key === "suspect_id" ? [...select.options]
          .find(option => option.value && option.value !== body[key]).value : body[key];
        select.dispatchEvent(new Event("change"));
      }
    }, body, wrong);
    await click("#ac-review");
    await until(".ac-confirmation[open]");
    assert.match(await read(".ac-support"), /Who · Insufficient support/);
    assert.match(await read(".ac-confirmation"), /File with weak proof/);
    assert.equal(await read(".ac-reconstruction"), undefined);
    await press("Return to filing", ".ac-confirmation");

    const proof = {
      who: ["duet_cylinder", "passage_plan", "call_slip", "collector_call", "collector_crane"],
      how: ["opening_plate", "display_case", "tray_log", "replica_invoice"],
      why: wrong ? ["sale_notice"] : ["sale_notice", "safe_papers", "buyer_wire", "curator_voss"],
    };
    await chooseProof(proof);

    await click("#ac-review");
    await until(".ac-confirmation[open]");
    assert.match(await read(".ac-support"), /Who · Supported/);
    assert.match(await read(".ac-support"), wrong ? /Why · Partial support/ : /Why · Supported/);
    if (!mobile) await screenshot("06-confirm-accusation-spoilers");
    assert.equal(await ui(() => writes.filter(({name, body}) => name === "accuse" && body.confirmed).length), 0);
    await press("Return to filing", ".ac-confirmation");
    await click("#tab-explore");
    await click("#tab-accusation");
    assert.equal(await ui(() => document.querySelectorAll(".ac-proof input:checked").length),
      Object.values(proof).flat().length);
    await click("#ac-review");
    await ui(() => { failFinal = true; });
    const confirm = wrong ? "File with weak proof" : "Confirm accusation";
    await press(confirm, ".ac-confirmation");
    assert.match(await read(".ac-confirmation .ac-status"), /Try confirming again/);
    assert.equal(await read(".ac-reconstruction"), undefined);
    await press(confirm, ".ac-confirmation");
    await until("#ac-result");
    assert.equal(await read("#ac-result"), wrong ? "Case closed" : "Case solved");
    assert.match(await read(".ac-epilogue-account"), wrong ? /2 of 3/ : /3 of 3/);
    assert.match(await read(".ac-epilogue .ac-support"), wrong ? /Why · Partial support/ : /Why · Supported/);
    assert.ok(await read(".ac-reconstruction"));
    if (!mobile && !wrong) await screenshot("07-reconstruction-spoilers", true);
    assert.equal(await read("#tab-explore"), undefined);
    await click("#tab-casebook");
    assert.match(await read(".ac-timeline-list"), /Compare the clasp/);
    assert.equal(await read("#ac-pin"), undefined);
    const closedId = await ui(() => latestView.session_id);
    assert.equal(await read("#start"), "Start another investigation");
    await ui(() => { document.querySelector("#case-choice").value = "offline/wren_clock"; });
    await click("#start");
    assert.match(await read("#investigation"), /Offline sample.*The Wren Clock/s);
    assert.notEqual(await ui(() => latestView.session_id), closedId);
    assert.deepEqual(await ui(() => [latestView.evidence, latestView.claims, latestView.history, latestView.result]),
      [[], [], [], null]);
  }
}

async function publicFixture() {
  // One public midgame fixture verifies retracted testimony survives independently of interview history.
  const snapshot = structuredClone(fixtures.midgame.view);
  snapshot.session_id = "ui-fixture-generated";
  snapshot.source = "generated";
  snapshot.current_room_id = "east_wing";
  snapshot.rooms = [{id: "east_wing", name: "Winter salon", description: "Rain beats against the glass."}];
  const props = Array.from({length: 7}, (_, index) => ({
    id: "generated_prop_" + index, room_id: "east_wing", name: "Estate object " + index,
    unlocked: true, collected: false, puzzle_id: null,
  }));
  snapshot.objects = props;
  snapshot.evidence = [];
  snapshot.history = [];
  snapshot.methods = [{id: "estate_method", label: "Exchanged the parcel"}];
  snapshot.motives = [{id: "estate_motive", label: "Conceal an inheritance"}];
  snapshot.claims[0].superseded = true;
  await ui(snapshot => { fixture = {...snapshot, session_id: "ui-fixture-replay", replayed: true}; }, snapshot);
  await click("#start");
  assert.match(await read("#investigation"), /Factually verified case replay/);
  await ui(snapshot => { fixture = snapshot; }, snapshot);
  await click("#start");
  assert.match(await read("#investigation"), /Live generation/);
  assert.equal(await read("#ac-room-title"), "Winter salon");
  assert.equal(await ui(() => document.querySelectorAll(".ac-hotspot, .ac-other-props button").length), 7);
  await click("#generated_prop_6");
  await click("#ac-examine");
  assert.match(await read(".ac-evidence-copy"), /Generated estate observation/);
  await until(".ac-evidence-copy--observation");
  assert.equal(await ui(() => writes.at(-1).body.object_id), "generated_prop_6");
  await click("#tab-casebook");
  assert.match(await read(".ac-book-index"), /Retracted statement/);
  await ui(() => document.querySelector(".ac-record-list:last-child button").click());
  assert.match(await read(".ac-book-page blockquote"), /aisle/);
  await click("#tab-accusation");
  await ui(() => {
    for (const select of document.querySelectorAll(".ac-theory select")) {
      select.selectedIndex = 1;
      select.dispatchEvent(new Event("change"));
    }
  });
  await chooseProof({who: [snapshot.claims[0].id], how: ["new_observation"]});
  await click("#ac-review");
  await until(".ac-confirmation[open]");
  assert.match(await read(".ac-confirmation"), /Conceal an inheritance/);
  const filing = await ui(() => writes.at(-1).body);
  assert.equal(filing.method_id, "estate_method");
  assert.deepEqual(filing.citations.how.evidence_ids, ["new_observation"]);
  assert.match(await read(".ac-support"), /retracted statements are kept as context/);
}

try {
  await cdp("Page.enable");
  await cdp("Runtime.enable");
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `
    let failFinal = false;
    let fixture = null;
    let latestView = null;
    const writes = [];
    const realFetch = window.fetch.bind(window);
    window.fetch = async (path, init) => {
      const name = path.split("/").slice(5).join("/");
      const body = JSON.parse(init.body);
      const json = (data, code = 200) => new Response(JSON.stringify(data), {status: code});
      const entry = {name, body};
      writes.push(entry);
      if (failFinal && name === "accuse" && body.confirmed) {
        failFinal = false;
        return json({detail: "Please try again."}, 502);
      }
      if (fixture) {
        if (name === "accuse") return json({...fixture, filing_review: {
          citations: body.citations,
          support: {who: "insufficient", how: "partial", why: "insufficient"},
          excluded_claim_ids: body.citations.who.claim_ids,
        }});
        if (name === "inspect") {
          const object = fixture.objects.find(object => object.id === body.object_id);
          object.collected = true;
          fixture.evidence.push({id: "new_observation", room_id: object.room_id, object_id: object.id,
            title: "New observation", text: "Generated estate observation."});
        }
        return json(fixture);
      }
      const response = await realFetch(path, init);
      entry.status = response.status;
      if (response.ok) {
        const packet = await response.clone().json();
        latestView = packet.view ?? packet;
      }
      return response;
    };
  `});
  await play();
  console.log("Desktop: reference walkthrough, interviews, NPC deferral and defense, both locks, casebook, incomplete proof, correct closure and new sample");
  if (liveMock) console.log("Mocked character SDK: unauthorized selection rejected, timeout recovered, unverified reply labeled, histories isolated");
  await play({wrong: true, mobile: true});
  console.log("Mobile: reference walkthrough, interviews, personal alibi and challenge, both locks, casebook, wrong closure and new sample");
  await publicFixture();
  console.log("Fixture: generated room and prop IDs, overflow props and retracted testimony without history");
  assert.deepEqual(errors, [], "No uncaught browser errors");
} finally {
  socket.close();
  await fetch(chrome + "/json/close/" + target.id);
}

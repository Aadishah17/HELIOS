// Exercise real, transient QR images. Neither token nor owner credential touches argv or a log.
const { spawnSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const { writeFileSync } = require("node:fs");
const path = require("node:path");
const { isDeepStrictEqual } = require("node:util");
const root = path.resolve(__dirname, "..");
const { chromium } = require(require.resolve("@playwright/test", { paths: [path.join(root, "web")] }));
const web = process.argv.includes("--preview") ? "http://127.0.0.1:4173" : "http://127.0.0.1:5173";
const api = "http://127.0.0.1:8000/api/v1";
const pkg = "dev.helios.walk";
const browserOnly = process.argv.includes("--browser-only");
const stress = process.argv.includes("--cold-wave");
const enforce = (condition, message) => { if (!condition) throw new Error(message); };
let phase = "setup";

function checkQr(image) {
  const cv = spawnSync("python", ["-c", [
    "import cv2,sys,numpy as np",
    "data=np.frombuffer(sys.stdin.buffer.read(),dtype=np.uint8)",
    "qr=cv2.imdecode(data,cv2.IMREAD_GRAYSCALE)",
    "assert qr.shape[0]<=1920 and qr.shape[1]<=1920",
    "reader=cv2.QRCodeDetector()",
    "for scale in (1, 2, 3):",
    "    sample=qr if scale==1 else cv2.resize(qr,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)",
    "    url=reader.detectAndDecode(sample)[0]",
    "    if url:",
    "        sys.stdout.write(url)",
    "        break",
  ].join("\n")], { input: image, timeout: 12000, windowsHide: true });
  const url = cv.stdout.toString("utf8");
  if (cv.status !== 0) phase += " (decoder failed)";
  else if (!url) phase += " (no QR detected)";
  enforce(cv.status === 0 && /^https:\/\/helios\.example\/share#[\w-]{43}$/.test(url), "Invalid QR");
  return new URL(url).hash.slice(1);
}

function adb(args, input) {
  const result = spawnSync("adb", ["-e", ...args], {
    input, timeout: 180000, maxBuffer: 4e6, windowsHide: true,
  });
  if (result.status !== 0) {
    console.error("ADB operation", args[0], result.status, result.error?.code);
    throw new Error("ADB command failed");
  }
  return result.stdout;
}

function instrument(method) {
  const log = adb(["shell", "am", "instrument", "-w", "-e", "class",
    pkg + ".HandoffTest#" + method, "-e", "browserHandoff", "true",
    pkg + ".test/androidx.test.runner.AndroidJUnitRunner"]).toString("utf8");
  // Only retain aggregate status. Android test diagnostics can include input text.
  if (!/\bOK \(1 test\)/.test(log) || /FAILURES|INSTRUMENTATION_FAILED|AssumptionViolated/.test(log)) {
    const lines=[...new Set(log.match(/\b(?:[a-zA-Z]{2,30}\.kt:\d{1,4}|[a-zA-Z]{2,40}(?:Exception|Error)|OK \(\d tests\)|INSTRUMENTATION_FAILED)\b/g) || [])];
    console.error(method,lines.slice(0,14));
    throw new Error("Android test failed");
  }
}

function transferQr(png, envelope) {
  for (const [name, bytes] of [["helios-in.png", png], ["helios-check.json", envelope]]) {
    phase = "copy and verify " + name + " in the test application's private cache";
    const file = "cache/" + name;
    // On Windows exec-in can finish before the guest has flushed its last
    // buffer. Verify the entire file before instrumentation reads it.
    for (let attempt = 0; attempt < 3; attempt++) {
      adb(["exec-in", "run-as", pkg, "dd", "of=" + file, "bs=8192"], bytes);
      const copy = adb(["exec-out", "run-as", pkg, "cat", file]);
      if (copy.equals(bytes)) break;
      if (attempt === 2) {
        console.error("Guest byte count", copy.length, "expected", bytes.length);
        throw new Error("ADB transfer truncated");
      }
    }
  }
  phase = "native scanner, immutable view, offline restoration and Lens reconstruction";
  instrument("browserRoundTrip");
  phase = "decode QR produced on Android";
  return checkQr(adb(["exec-out", "run-as", pkg, "cat", "cache/helios-out.png"]));
}

function report(snapshot) {
  const c = snapshot.comparison;
  const chosen = c.routes.find(r => r.preference === c.recommended);
  enforce(chosen.segments.length > 0 && chosen.geometry.coordinates.length === chosen.segments.length + 1, "Invalid step order");
  const simulation=snapshot.winterverse;
  enforce(simulation && simulation.simulated && simulation.scenario.hours.length===24,"Missing Winterverse");
  enforce(simulation.routeId===chosen.id && isDeepStrictEqual(snapshot.scenario.winter,simulation.settings),"Detached simulation");
  enforce(Date.parse(simulation.scenario.hours[0].time)===Date.parse(snapshot.scenario.walk.departure),"Incorrect simulation time");
  if(stress) enforce(snapshot.scenario.walk.edits[0].heightM===160 && simulation.scenario.hours[0].airC===2 && simulation.scenario.totals.constrainedHours>0,"Cold wave lost");
  return {
    dataset: snapshot.datasetVersion, model: snapshot.modelVersion, route: chosen.id,
    layer:snapshot.scenario.layer, departure: snapshot.scenario.walk.departure, zone: snapshot.scenario.walk.zone,
    durationSeconds: chosen.durationSeconds, sunSeconds: chosen.sunSeconds, samples: chosen.segments.length,
    geometrySha256: createHash("sha256").update(JSON.stringify(chosen.geometry)).digest("hex"),
    stepOrderSha256: createHash("sha256").update(JSON.stringify(chosen.segments)).digest("hex"),
    edits: snapshot.scenario.walk.edits.length,
    winterVersion: simulation.modelVersion, simulated:true, towerM:snapshot.scenario.walk.edits[0]?.heightM,
    hourlySha256:createHash("sha256").update(JSON.stringify(simulation.scenario.hours)).digest("hex"),
    totals:simulation.scenario.totals,
  };
}

async function run() {
  const browser = await chromium.launch({args:["--enable-unsafe-swiftshader"]});
  const page = await browser.newPage({ viewport: {width:1440,height:900}, reducedMotion:"reduce" });
  page.setDefaultTimeout(45000);
  let created, token, nativeStarted = false;
  const result = { checkedAt: new Date().toISOString(), chromium:browser.version(), source:"local",
    mode:browserOnly ? "Browser QR loopback" : "Chromium QR to Android emulator and Lens QR to Chromium" };
  try {
    if (!browserOnly) {
      enforce(adb(["shell","getprop","ro.kernel.qemu"]).toString().trim()==="1","Use a single test emulator");
      result.androidApi = Number(adb(["shell","getprop","ro.build.version.sdk"]).toString().trim());
    }
    phase = "load the demo Twin";
    // Compute on this host so platform-specific floating-point roundoff in
    // geodesics cannot mask a regression or make a correct reset fail.
    const original = await page.request.post(api+"/routes/compare", {
      data: require("../contracts/walk.json"),
    });
    enforce(original.ok(), "Demo comparison unavailable");
    const expected = (await original.json()).data;
    const fixture = require("../contracts/fixtures/routes.json").data;
    enforce(expected.routes.length === fixture.routes.length &&
      expected.routes.every((route, index) => {
        const reference = fixture.routes[index];
        return route.id === reference.id &&
          Math.abs(route.durationSeconds - reference.durationSeconds) < 1e-6 &&
          Math.abs(route.sunSeconds - reference.sunSeconds) < 1e-6;
      }), "Demo differs from reference");
    await page.goto(web+"/twin");
    const button = name=>page.getByRole("button",{name,exact:true});
    const matching=r=>r.ok() && r.url().endsWith("/simulation/winterverse") &&
      r.request().postDataJSON().walk.edits[0]?.heightM===(stress?160:52) &&
      (!stress || r.request().postDataJSON().walk.weather.airC===2);
    const study = page.waitForResponse(r=>r.url().endsWith("/simulation/compare") && r.ok() &&
      r.request().postDataJSON().walk.edits[0]?.heightM===(stress?160:52));
    const cold=page.waitForResponse(matching);
    const pair = Promise.all([study, cold]);
    // Register a rejection handler before initiating any UI operation.
    pair.catch(() => {});
    if(stress){
      await button("Winterverse").click();
      await button("Cold wave").click();
      await button("50-storey study").click();
    } else {
      await button("Add demo tower").click();
    }
    const [comparisonResponse, winterResponse] = await pair;
    const edited = (await comparisonResponse.json()).data.after.comparison;
    const expectedReport=(await winterResponse.json()).data;
    phase = "open the informed share dialog";
    await button("Share scenario").click();
    await page.getByLabel("Link duration").selectOption("10");
    const saved = page.waitForResponse(r=>r.url().endsWith("/scenarios") && r.status()===201);
    saved.catch(() => {});
    await button("Create read-only link").click();
    phase = "save edited walk";
    created = (await (await saved).json()).data;
    enforce(created.snapshot.scenario.walk.edits.length===1 && isDeepStrictEqual(edited,created.snapshot.comparison),"Edited route differs");
    enforce(isDeepStrictEqual(expectedReport,created.snapshot.winterverse),"Hourly results not preserved");
    phase = "read the rendered QR";
    const qr = await page.locator(".qr svg").screenshot({animations:"disabled"});
    token = checkQr(qr);
    phase = "resolve QR and compare server response";
    const resolve = await page.request.post(api+"/shares/resolve", { data:{token} });
    const raw = await resolve.body();
    const envelope = JSON.parse(raw);
    enforce(resolve.ok() && isDeepStrictEqual(created.snapshot,envelope.data),"Mismatch on first resolution");
    result.forward=report(envelope.data);
    let reverse=token;
    if (!browserOnly) {
      nativeStarted=true;
      phase = "copy QR and canonical comparison into the test application's private cache";
      reverse=transferQr(qr, raw);
      enforce(reverse!==token,"Expected a new Lens share");
    }
    phase = "open returned snapshot in an independent browser context";
    const receiver=await browser.newPage({viewport:{width:1440,height:900}});
    await receiver.goto(web+"/share#"+reverse);
    phase="confirm the returned scenario";
    const response=receiver.waitForResponse(r=>r.url().endsWith("/shares/resolve") && r.request().method()==="POST");
    response.catch(() => {});
    await receiver.getByRole("dialog").getByRole("button",{name:"Open shared snapshot",exact:true}).click();
    phase="resolve the returned scenario";
    const resolved = await response;
    if (!resolved.ok()) phase += " (HTTP " + resolved.status() + ")";
    enforce(resolved.ok(), "Returned snapshot unavailable");
    const incoming=(await resolved.json()).data;
    phase="verify the frozen scene, selected interval and restored local time";
    await receiver.getByText("Read-only snapshot",{exact:true}).waitFor();
    enforce(!new URL(receiver.url()).hash, "Token retained in address");
    const walk=incoming.scenario.walk;
    enforce(await receiver.getByLabel("Departure time",{exact:true}).inputValue()===walk.departure.slice(11,16),"Wrong Twin time");
    enforce(await receiver.getByLabel("Local date",{exact:true}).inputValue()===walk.departure.slice(0,10),"Wrong Twin date");
    result.returned = report(incoming);
    if (browserOnly) {
      enforce(isDeepStrictEqual(envelope.data,incoming),"Loopback differs");
    } else {
      const candidate=incoming.scenario.lens.candidate;
      enforce(new URL(receiver.url()).pathname==="/twin","Lens result did not open Twin");
      enforce(Date.parse(candidate.start)<=Date.parse(walk.departure) && Date.parse(walk.departure)<=Date.parse(candidate.end)
        && Date.parse(walk.departure)===Date.parse(candidate.time),"Lens window mismatch");
      result.lens={start:candidate.start,end:candidate.end,time:candidate.time,bearingDeg:candidate.shadowBearingDeg};
    }
    phase="reset to the unmodified demo";
    await receiver.getByRole("button",{name:"Launch Demo",exact:true}).click();
    const compare=receiver.getByRole("button",{name:"Compare walks",exact:true});
    await compare.waitFor();
    const fresh=receiver.waitForResponse(r=>r.url().endsWith("/routes/compare") && r.ok() && r.request().postDataJSON().edits.length===0);
    fresh.catch(() => {});
    await compare.click();
    const baseline=(await (await fresh).json()).data;
    enforce(isDeepStrictEqual(baseline,expected),"Reset did not restore baseline");
    result.resetRestored=true;
  } finally {
    const failedAt=phase;
    try {
      if (nativeStarted) {
        try {
          if(adb(["exec-out","run-as",pkg,"ls","cache"]).toString().includes("helios-test-owner")){
            instrument("browserCleanup"); result.androidCleaned=true;
          }
        }
        finally {
          adb(["shell","run-as",pkg,"rm","-f","cache/helios-in.png","cache/helios-out.png","cache/helios-check.json"]);
        }
      }
    } finally {
      try {
        if(created) {
          const deletion = await page.request.delete(api+"/scenarios/"+created.snapshot.id, {
            headers: {Authorization:"Bearer "+created.ownerKey},
          });
          enforce(deletion.status()===204,"Temporary snapshot cleanup failed");
          if(token) {
            const gone = await page.request.post(api+"/shares/resolve",{data:{token}});
            enforce([404,410].includes(gone.status()),"Token should have been invalidated");
            result.webCleaned=true;
          }
        }
      } finally { await browser.close(); phase=failedAt; }
    }
  }
  const summary=JSON.stringify(result,null,2)+"\n";
  if (process.argv.includes("--record")) {
    const name = (browserOnly ? "browser-loopback" : "emulator-roundtrip")+(stress?"-cold-wave":"")+".json";
    writeFileSync(path.join(root,"docs/evidence",name),summary);
  }
  process.stdout.write(summary);
}

run().catch(() => {
  // Never echo thrown Playwright errors containing link fragments.
  console.error("Handoff failed during " + phase + ". Check local test services and test builds.");
  process.exitCode=1;
});

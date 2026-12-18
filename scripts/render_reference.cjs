// Rasterize the metric SVG fixture through the locked Chromium renderer for Android.
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require(require.resolve("@playwright/test", {paths:[path.resolve(__dirname,"../web")]}));

(async () => {
  const root = path.resolve(__dirname, "../contracts");
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({viewport:{width:1000,height:720}, deviceScaleFactor:1});
    await page.goto(pathToFileURL(path.join(root,"lens-reference.svg")).href);
    await page.screenshot({path:path.join(root,"lens-reference.png"),animations:"disabled"});
  } finally {
    await browser.close();
  }
})().catch((error) => {console.error(error);process.exitCode=1;});

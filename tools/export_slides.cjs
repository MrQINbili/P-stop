// Run with Node.js, playwright-core and installed Chrome. The HTML is self-contained.
const { chromium } = require('playwright-core');
const fs = require('node:fs/promises');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const out = path.join(root, '成品');
const images = path.join(out, '逐页图片');
const deck = path.join(out, '停车场管理系统.html');
const viewport = { width: 1920, height: 1080 };

async function exportSlides() {
  await fs.mkdir(images, { recursive: true });
  await fs.copyFile(path.join(root, 'slides/deck.html'), deck);
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage({ offline: true, viewport, reducedMotion: 'reduce' });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(pathToFileURL(deck).href + '?audit=16:9');
    await page.waitForFunction(() => window.auditResults?.length);
    const audit = await page.evaluate(() => window.auditResults);
    assert.deepEqual(audit.filter(line => line.includes('✗')), []);
    const pages = page.locator('.deck > .slide');
    assert.equal(await pages.count(), audit.length);
    const seen = new Set();
    for (const [i, slide] of (await pages.all()).entries()) {
      const file = path.join(images, String(i + 1).padStart(2, '0') + '.png');
      const png = await slide.screenshot({ path: file });
      assert.equal(png.readUInt32BE(16), viewport.width);
      assert.equal(png.readUInt32BE(20), viewport.height);
      seen.add(require('node:crypto').createHash('sha256').update(png).digest('hex'));
    }
    assert.equal(seen.size, audit.length);
    assert.equal((await fs.readdir(images)).filter(s => /^\d+\.png$/.test(s)).length, audit.length);
    const diagram = path.join(root, 'docs/停车场ER图.svg');
    await page.setViewportSize({ width: 3600, height: 2600 });
    await page.goto(pathToFileURL(diagram).href);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: path.join(out, '停车场ER图.png') });
    assert.deepEqual(errors, []);
    console.log(audit.length, 'unique slides, 1920x1080; ER diagram, 3600x2600');
  } finally {
    await browser.close();
  }
}
exportSlides().catch(e => { console.error(e); process.exitCode = 1; });

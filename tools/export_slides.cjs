// Run with Node.js, playwright-core and installed Chrome. The HTML is self-contained.
const { chromium } = require('playwright-core');
const fs = require('node:fs/promises');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const out = path.join(root, '成品');
const images = path.join(out, '逐页图片');
const deck = path.join(out, '学籍管理系统.html');
const source = path.join(root, 'slides/deck.html');
const viewport = { width: 1920, height: 1080 };

function inspectPages(slides) {
  return slides.map((slide, i) => {
    const title = slide.querySelector('.title');
    title.dataset.pageIndex = i;
    const n = slide.querySelector('.pg')?.innerText.replace(/\s/g, '');
    const number = value => String(value).padStart(2, '0');
    const errors = [];
    if (n !== number(i + 1) + '/' + number(slides.length)) errors.push('页码顺序不符');
    if (window.auditResults[i]?.includes('✗')) errors.push(window.auditResults[i]);
    const box = slide.getBoundingClientRect();
    const em = parseFloat(getComputedStyle(slide).fontSize);
    const rects = [], sizes = new Set();
    const walker = document.createTreeWalker(slide, NodeFilter.SHOW_TEXT);
    const range = document.createRange();
    while (walker.nextNode()) {
      const node = walker.currentNode, el = node.parentElement;
      if (!node.textContent.trim() || el.closest('svg,dialog,.overview,[aria-hidden=true]')) continue;
      const style = getComputedStyle(el);
      const px = parseFloat(style.fontSize);
      const label = node.textContent.trim().slice(0, 15);
      if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) {
        errors.push('不可见 ' + label);
      }
      const minor = el.closest('.idx,.kicker,.foot,.zoom,small');
      if (!minor && !el.closest('.title')) {
        if (!sizes.size) {
          el.dataset.fontSample = 'body';
          el.dataset.pageIndex = i;
        }
        sizes.add(+px.toFixed(1));
        if (px < em * (el.closest('pre,code') ? 0.94 : 0.95) - 0.1) errors.push('字号偏小 ' + label);
      }
      range.selectNodeContents(node);
      for (const r of range.getClientRects()) {
        if (r.width < 1) continue;
        if (r.left < box.left - 1 || r.right > box.right + 1 || r.top < box.top - 1 ||
            r.bottom > box.bottom + 1) errors.push('越界 ' + label);
        const hit = rects.find(({ rect: a, owner }) => owner !== el && Math.min(r.right, a.right) - Math.max(r.left, a.left) > 2 &&
          Math.min(r.bottom, a.bottom) - Math.max(r.top, a.top) > Math.min(a.height, r.height) * 0.2);
        if (hit) errors.push('文字重叠 ' + hit.label + ' / ' + label);
        rects.push({ rect: r, label, owner: el });
      }
    }
    const style = getComputedStyle(title);
    if (parseFloat(style.fontSize) < 2.15 * em - 0.1) errors.push('标题偏小');
    range.selectNodeContents(title);
    if (range.getBoundingClientRect().height > 1.5 * parseFloat(style.lineHeight)) errors.push('标题换行');
    if (!title.innerText.trim() || !slide.querySelector('.body')?.innerText.trim()) errors.push('缺少正文或标题');
    for (const img of slide.querySelectorAll('img')) {
      if (!img.complete || !img.naturalWidth) errors.push('图片未加载 ' + (img.getAttribute('src') || ''));
    }
    return { page: n, title: title.innerText, titlePx: +parseFloat(style.fontSize).toFixed(1),
      bodyPx: [...sizes], errors: [...new Set(errors)] };
  });
}

async function verify(page) {
  const session = await page.context().newCDPSession(page);
  await session.send('DOM.enable');
  await session.send('CSS.enable');
  const report = {};
  for (const [ratio, width, height] of [['4:3', 1024, 768], ['16:10', 1440, 900], ['16:9', 1920, 1080]]) {
    await page.setViewportSize({ width, height });
    await page.goto(pathToFileURL(source).href + '?audit=' + ratio);
    await page.waitForFunction(() => window.auditResults?.length);
    const pages = page.locator('.deck > .slide');
    const rows = report[ratio] = await pages.evaluateAll(inspectPages);
    const { root: doc } = await session.send('DOM.getDocument');
    // Resolve platform fonts from rendered glyphs, not the CSS fallback list.
    for (const [role, selector] of [['title', '.title'], ['body', '[data-font-sample]']]) {
      const { nodeIds } = await session.send('DOM.querySelectorAll', {
        nodeId: doc.nodeId, selector: '.deck > .slide [data-page-index]' + selector
      });
      await Promise.all(nodeIds.map(async nodeId => {
        const { fonts } = await session.send('CSS.getPlatformFontsForNode', { nodeId });
        const { attributes } = await session.send('DOM.getAttributes', { nodeId });
        const row = rows[Number(attributes[attributes.indexOf('data-page-index') + 1])];
        row[role + 'Fonts'] = fonts.map(f => f.familyName);
        if (!fonts.length) row.errors.push('未检测到字体 ' + role);
      }));
    }
    await page.evaluate(() => document.querySelectorAll('[data-page-index]').forEach(el => {
      delete el.dataset.pageIndex;
      delete el.dataset.fontSample;
    }));
    assert.equal(rows.length, await page.evaluate(() => window.auditResults.length));
    assert.deepEqual(rows.map(r => r.title), report['4:3'].map(r => r.title));
  }
  const file = path.join(root, '.tmp', 'slide-audit.json');
  await fs.mkdir(path.dirname(file), { recursive: true });
  await fs.writeFile(file, JSON.stringify(report, null, 2));
  for (const [ratio, rows] of Object.entries(report)) {
    console.log(ratio, rows.length, 'slides checked');
    assert.deepEqual(rows.filter(r => r.errors.length).map(r => [r.page, r.errors]), []);
  }
  await session.detach();
  return report['16:9'].length;
}

async function exportSlides() {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage({ offline: true, viewport, reducedMotion: 'reduce' });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    const count = await verify(page);
    assert.deepEqual(errors, []);
    if (process.argv.includes('--check')) return;
    await fs.mkdir(images, { recursive: true });
    const stale = (await fs.readdir(images)).filter(s => /^\d+\.png$/.test(s) && parseInt(s, 10) > count);
    assert.deepEqual(stale, [], '请先移走超过新页数的旧图片 ' + stale.join(', '));
    await fs.copyFile(source, deck);
    const shots = path.join(out, 'shots');
    await fs.rm(shots, { recursive: true, force: true });
    await fs.cp(path.join(root, 'slides/shots'), shots, { recursive: true });
    const pages = page.locator('.deck > .slide');
    assert.equal(await pages.count(), count);
    const seen = new Set();
    for (const [i, slide] of (await pages.all()).entries()) {
      const file = path.join(images, String(i + 1).padStart(2, '0') + '.png');
      const png = await slide.screenshot({ path: file });
      assert.equal(png.readUInt32BE(16), viewport.width);
      assert.equal(png.readUInt32BE(20), viewport.height);
      seen.add(require('node:crypto').createHash('sha256').update(png).digest('hex'));
    }
    assert.equal(seen.size, count);
    assert.equal((await fs.readdir(images)).filter(s => /^\d+\.png$/.test(s)).length, count);
    const diagram = path.join(root, 'docs/学籍ER图.svg');
    await page.setViewportSize({ width: 3600, height: 2600 });
    await page.goto(pathToFileURL(diagram).href);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: path.join(out, '学籍ER图.png') });
    assert.deepEqual(errors, []);
    const exported = await browser.newPage({ offline: true, viewport });
    await exported.goto(pathToFileURL(deck).href);
    const missing = await exported.evaluate(() => [...document.images]
      .filter(img => !img.complete || !img.naturalWidth).map(img => img.getAttribute('src')));
    assert.deepEqual(missing, [], '导出成品中的图片未加载');
    await exported.close();
    console.log(count, 'unique slides, 1920x1080; ER diagram, 3600x2600');
  } finally {
    await browser.close();
  }
}
exportSlides().catch(e => { console.error(e); process.exitCode = 1; });

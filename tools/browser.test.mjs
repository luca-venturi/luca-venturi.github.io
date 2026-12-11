import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { extname } from 'node:path';
import { test } from 'node:test';
import { chromium } from 'playwright';

const root = new URL('../', import.meta.url);
const projectPath = '/slitherlink/';
const contentTypes = {
  '.css': 'text/css',
  '.html': 'text/html',
  '.jpg': 'image/jpeg',
  '.js': 'text/javascript',
  '.svg': 'image/svg+xml',
};
const oldShapeModules = new Set(['js/daily.js', 'js/i18n.js', 'js/engine/grids.js']);
const oldImporters = new Set([
  'js/app.js', 'js/game.js', 'js/generator-client.js', 'js/worker.js', 'js/engine/generator.js',
]);

function previousModule(path, source) {
  // Emulate the browser carrying the pre-Cairo kind names and imports at the old URLs.
  if (oldShapeModules.has(path)) return source.toString().replaceAll('cairo', 'octagon');
  if (oldImporters.has(path)) return source.toString().replace(/\?v=[\w.-]+/g, '');
  return source;
}

async function serveProject(t) {
  const server = createServer(async (request, response) => {
    const url = new URL(request.url, 'http://localhost');
    const path = url.pathname.slice(projectPath.length) || 'index.html';
    const file = new URL(path, root);
    const contentType = contentTypes[extname(path)];
    if (!url.pathname.startsWith(projectPath) || !file.href.startsWith(root.href) || !contentType) {
      response.writeHead(404).end();
      return;
    }
    try {
      const source = await readFile(file);
      response.writeHead(200, { 'Content-Type': contentType });
      response.end(url.search ? source : previousModule(path, source));
    } catch {
      response.writeHead(404).end();
    }
  });
  t.after(() => new Promise((resolve) => {
    server.close(resolve);
    server.closeAllConnections();
  }));
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  return `http://127.0.0.1:${server.address().port}${projectPath}`;
}

async function checkBoard(page, size, corners, count, kind, daily) {
  const caption = page.locator('#caption');
  const shape = kind ? ` ${kind}` : '';
  await caption.filter({ hasText: new RegExp(`${size} × ${size}${shape} · Medium$`, 'i') }).waitFor();
  assert.equal((await caption.textContent()).startsWith('Daily · '), daily);
  const sides = await page.locator('#board .faces polygon').evaluateAll((faces) =>
    faces.map((face) => face.points.numberOfItems));
  assert.deepEqual(sides, Array(count).fill(corners));
}

test('Cairo Daily and Practice open after an upgrade on the GitHub Pages project path', { timeout: 45_000 }, async (t) => {
  const site = await serveProject(t);
  const browser = await chromium.launch({ executablePath: process.env.SLITHERLINK_TEST_CHROMIUM });
  t.after(() => browser.close());
  const context = await browser.newContext({ timezoneId: 'UTC' });
  await context.route('**/*', (route) => route.request().url().startsWith(site) ? route.continue() : route.abort());
  const page = await context.newPage();
  page.setDefaultTimeout(10_000);
  await page.clock.setFixedTime(new Date('2026-12-11T12:00:00Z'));
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'hardwareConcurrency', { value: 2 });
    Object.defineProperty(crypto, 'getRandomValues', { value: (values) => values.fill(123456) });
  });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto(site);
  await checkBoard(page, 10, 4, 100, '', true);

  const newGame = page.getByRole('button', { name: /^new game$/i });
  const start = page.getByRole('button', { name: /^start$/i });
  const cairo = page.locator('#shape-choices [data-kind="cairo"]');
  await newGame.click();
  await cairo.click();
  assert.equal(await cairo.getAttribute('aria-checked'), 'true', errors.join('\n'));
  assert.equal(await cairo.textContent(), 'cairo');
  assert.equal(await page.getByRole('radio', { name: /^daily$/i }).getAttribute('aria-checked'), 'true');
  await start.click();
  await checkBoard(page, 10, 5, 200, 'cairo', true);

  await newGame.click();
  await page.getByRole('radio', { name: /^practice$/i }).click();
  await page.locator('[data-size="7"]').click();
  await start.click();
  await checkBoard(page, 7, 5, 98, 'cairo', false);
  assert.equal(new URL(page.url()).hash, '#cairo-7x7-3-123456');
  assert.deepEqual(errors, []);
});

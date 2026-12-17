import { test, expect } from '@playwright/test';

const password = process.env.DEMO_PASSWORD;
test.beforeAll(() => { if (!password) throw new Error('Load DEMO_PASSWORD from .env before browser tests.'); });
async function login(page, username) {
  await page.goto('/');
  await page.getByLabel(/^Username/).fill(username);
  await page.getByLabel(/^Password/).fill(password);
  await page.getByRole('button', { name: 'Sign in to workspace' }).click();
  await expect(page.getByRole('heading', { name: 'Operations overview' })).toBeVisible();
}
test('administrator creates, finds, moves, and deactivates an asset', async ({ page }) => {
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await login(page, 'superadmin');
  await expect(page.getByText('Live connected', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Assets', exact: true }).click();
  await page.getByRole('button', { name: 'Add asset', exact: true }).click();
  const name = `Browser test tool ${Date.now()}`;
  await page.getByLabel(/^Asset name/).fill(name);
  await page.getByLabel(/^RFID tag ID/).fill(`E2E-${Date.now()}`);
  await page.getByLabel(/^Category/).fill('Tools');
  await page.getByLabel('Assigned to', { exact: true }).fill('Test Operator');
  await page.getByLabel('Initial zone').selectOption({ label: 'Stores' });
  await page.getByRole('button', { name: 'Save asset' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('textbox', { name: 'Search assets' }).fill(name);
  await page.getByRole('link', { name: new RegExp(name) }).first().click();
  await expect(page.getByRole('heading', { name })).toBeVisible();
  await page.getByLabel('Manual check-in / check-out').selectOption({ label: 'Dispatch' });
  await page.getByRole('button', { name: 'Update location' }).click();
  await expect(page.getByText('Moved by superadmin')).toBeVisible();
  page.once('dialog', d => d.accept());
  await page.getByRole('button', { name: 'Deactivate', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Deactivate', exact: true })).toHaveCount(0);
  expect(errors).toEqual([]);
});
test('viewer sees read-only UI and direct admin URL is denied', async ({ page }) => {
  await login(page, 'viewer');
  await expect(page.getByRole('link', { name: 'Add asset', exact: true })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Team members', exact: true })).toHaveCount(0);
  await page.goto('/users');
  await expect(page.getByText('Access denied.', { exact: false })).toBeVisible();
  await page.goto('/reports');
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download CSV' }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^trackpoint-.*\.csv$/);
});
test('manager receives only Stores and mobile layout stays within viewport', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page, 'manager');
  await expect(page.getByRole('heading', { name: 'Stores', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Dispatch', exact: true })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Assembly', exact: true })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await page.getByRole('link', { name: 'Assets', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Your asset directory.' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
test('all management screens load and custom role can be created', async ({ page }) => {
  await login(page, 'superadmin');
  for (const [path, title] of [['/readers', 'Connected to the floor.'], ['/alerts', 'Nothing out of sight.'], ['/users', 'The people behind the moves.'], ['/audit', 'A clear trail of every action.']]) {
    await page.goto(path);
    await expect(page.getByRole('heading', { name: title })).toBeVisible();
    await expect(page.getByRole('alert')).toHaveCount(0);
  }
  await page.goto('/roles');
  await page.getByRole('button', { name: 'Create role' }).click();
  const name = `Browser auditor ${Date.now()}`;
  await page.getByLabel(/^Role name/).fill(name);
  await page.getByLabel('View the audit log').check();
  await page.getByRole('button', { name: 'Save role' }).click();
  await expect(page.getByRole('heading', { name })).toBeVisible();
});

test('session is an HttpOnly cookie: no token in storage, survives reload, logout ends it', async ({ page, context }) => {
  await login(page, 'superadmin');
  const stored = await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]));
  expect(stored.toLowerCase()).not.toContain('token');
  expect(await page.evaluate(() => document.cookie)).not.toContain('trackpoint_session');
  const cookie = (await context.cookies()).find(c => c.name === 'trackpoint_session');
  expect(cookie.httpOnly).toBe(true);
  expect(cookie.sameSite).toBe('Strict');
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Operations overview' })).toBeVisible();
  await expect(page.getByText('Live', { exact: false }).first()).toBeVisible();
  await page.getByTitle('Sign out').click();
  await expect(page.getByRole('button', { name: 'Sign in to workspace' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('button', { name: 'Sign in to workspace' })).toBeVisible();
});
test('admin changes the unseen threshold from the Readers page; viewer cannot', async ({ page }) => {
  await login(page, 'superadmin');
  await page.goto('/readers');
  const box = page.getByLabel('Minutes');
  await box.fill('7');
  await page.getByRole('button', { name: 'Save threshold' }).click();
  await expect(page.getByText('Unseen threshold saved')).toBeVisible();
  await page.reload();
  await expect(page.getByLabel('Minutes')).toHaveValue('7');
  await page.getByLabel('Minutes').fill('0.1');
  await page.getByRole('button', { name: 'Save threshold' }).click();
  await expect(page.getByText(/between|at least|30/i).first()).toBeVisible();
  await page.getByLabel('Minutes').fill('10');
  await page.getByRole('button', { name: 'Save threshold' }).click();
  await expect(page.getByText('Unseen threshold saved')).toBeVisible();
});
test('viewer sees the threshold read-only', async ({ page }) => {
  await login(page, 'viewer');
  await page.goto('/readers');
  await expect(page.getByLabel('Minutes')).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Save threshold' })).toHaveCount(0);
});

test('live floor shows zones, movements, and the alert bell sits in the header corner', async ({ page }) => {
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await login(page, 'superadmin');
  const bell = page.locator('.topbar-right').getByRole('link', { name: /unseen asset alerts|No unseen/ });
  await expect(bell).toBeVisible();
  const box = await bell.boundingBox();
  const viewport = page.viewportSize();
  expect(box.x + box.width).toBeGreaterThan(viewport.width - 80); // right-hand corner
  expect(box.y).toBeLessThan(72); // inside the header
  await page.getByRole('link', { name: 'Live floor' }).click();
  await expect(page.getByRole('heading', { name: 'Live floor' })).toBeVisible();
  for (const zone of ['Stores', 'Assembly', 'Dispatch'])
    await expect(page.locator('.floor-zone').getByRole('heading', { name: zone })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Recent movements' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Rejected scans' })).toBeVisible();
  await page.locator('.floor-tag').first().click();
  await expect(page.getByRole('status').filter({ hasText: 'is in' })).toBeVisible();
  expect(errors).toEqual([]);
});
test('viewer sees the floor but no simulator or rejected scans', async ({ page }) => {
  await login(page, 'viewer');
  await page.getByRole('link', { name: 'Live floor' }).click();
  await expect(page.getByRole('heading', { name: 'Live floor' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Reader simulator' })).toHaveCount(0);
  await expect(page.getByRole('region', { name: 'Rejected scans' })).toHaveCount(0);
});

test('a movement is pushed to the open Live floor over the WebSocket, without a reload', async ({ page }) => {
  await login(page, 'superadmin');
  await page.getByRole('link', { name: 'Live floor' }).click();
  await expect(page.getByText('Live connected', { exact: true })).toBeVisible();
  const headers = { 'X-Requested-With': 'TrackPoint' };
  const zones = (await (await page.request.get('/api/zones/')).json());
  const zoneList = zones.results || zones;
  const id = (name) => zoneList.find((z) => z.name === name).id;
  const tag = `PUSH-${Date.now()}`;
  const created = await page.request.post('/api/assets/', {
    headers,
    data: { name: 'Push test tool', tag_id: tag, category: 'Tools', current_zone: id('Stores') },
  });
  expect(created.ok()).toBeTruthy();
  const asset = await created.json();
  const tagButton = page.locator(`.floor-tag[title*="${tag}"]`);
  const inZone = (name) =>
    page.locator('.floor-zone', { has: page.getByRole('heading', { name, exact: true }) }).locator(`.floor-tag[title*="${tag}"]`);
  await expect(inZone('Stores')).toBeVisible({ timeout: 8000 });
  // The 15 s polling fallback cannot explain a change inside 6 s: this must have been pushed.
  const moved = await page.request.post(`/api/assets/${asset.id}/move/`, { headers, data: { zone: id('Assembly') } });
  expect(moved.ok()).toBeTruthy();
  await expect(inZone('Assembly')).toBeVisible({ timeout: 6000 });
  await expect(inZone('Stores')).toHaveCount(0);
  await expect(tagButton).toHaveCount(1);
  await page.request.post(`/api/assets/${asset.id}/deactivate/`, { headers });
});

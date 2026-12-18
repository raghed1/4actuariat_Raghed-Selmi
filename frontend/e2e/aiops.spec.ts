import { expect, test } from '@playwright/test';

test('keeps inference failures explicit without showing a healthy budget', async ({ page }) => {
  await page.route('**/api/control-center/aiops', route => route.fulfill({ status: 503 }));
  await page.goto('/devops');
  await page.getByRole('link', {name: 'AIOps & fiabilité'}).click();
  await expect(page.getByText(/Collecteur AIOps indisponible/)).toBeVisible();
  await expect(page.getByText('Objectif atteint')).toHaveCount(0);
});

test('inspects both live shadow models and their evidence on mobile', async ({page}) => {
  test.skip(process.env['E2E_LIVE_AIOPS'] !== '1', 'Requires the optional live inference service');
  await page.setViewportSize({width: 390, height: 844});
  await page.goto('/devops/aiops');
  await expect(page.getByRole('heading', {name: 'Budget d’erreur'})).toBeVisible();
  await page.getByText('Traçabilité du modèle').click();
  const run = page.locator('app-aiops code').first();
  await expect(run).toHaveText(/^[a-f0-9]{32}$/);
  const initial = await run.innerText();
  await page.getByRole('button', {name:'Projets', exact:true}).click();
  await expect(run).not.toHaveText(initial);
  await expect(page.getByRole('slider')).toBeVisible();
  await page.getByRole('slider').press('Home');
  await page.getByText('Suivre la dernière mesure').click();
  const download = page.waitForEvent('download');
  await page.getByRole('button', {name:/Exporter la preuve/}).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(/^aiops-projects-\d+\.json$/);
  const stream = await file.createReadStream();
  let text = '';
  for await (const chunk of stream) text += chunk;
  const proof = JSON.parse(text);
  expect(proof.service.model.run).toEqual(await run.innerText());
  expect(proof.service.model.trees).toBeUndefined();
  expect(proof.scope).toEqual('shadow');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

import { expect, test } from '@playwright/test';

test('opens the Control Center and inspects historical validation evidence', async ({ page }) => {
  await page.goto('/entreprises');
  await page.getByRole('link', { name: 'DevOps Control Center' }).click();
  await expect(page.getByRole('heading', { name: 'DevOps Control Center' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Intégrations' })).toBeVisible();
  await page.getByRole('link', { name: /Vérifications en échec/ }).click();
  await expect(page.getByLabel('Résultat')).toHaveValue('failed');
  await expect(page.locator('tbody tr').first()).toContainText('Échec');
  await page.getByLabel('Résultat').selectOption('all');
  await page.getByRole('link', { name: 'Validation Lab', exact: true }).click();
  await page.getByRole('searchbox', { name: 'Rechercher' }).fill('Restauration MySQL');
  await expect(page.locator('tbody tr')).toHaveCount(1);
  await expect(page.getByRole('row').last()).toContainText('Historique');
  await page.getByRole('link', { name: 'Restauration MySQL et contrôle des données' }).click();
  await expect(page).toHaveURL(/\/devops\/validation\/mysql-restore$/);
  await expect(page.getByRole('heading', { name: 'Résultat observé' })).toBeVisible();
  await page.getByText('mysql-proof.txt', { exact: true }).click();
  await expect(page.getByText('SHA-256', { exact: false })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Restauration MySQL et contrôle des données' })).toBeVisible();
});

test('provides dedicated monitoring and read-only operations pages', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/devops/monitoring');
  await expect(page.getByRole('heading', { name: 'Monitoring', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Prometheus', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Opérations', exact: true }).click();
  await expect(page.getByText('Le Control Center est disponible en lecture seule.')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Gestion des projets' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('keeps the archived Jenkins scan and failed k6 results inspectable', async ({ page }) => {
  await page.goto('/devops/security');
  await expect(page.getByRole('heading', { name: 'Sécurité archivée · Jenkins #9' })).toBeVisible();
  await expect(page.getByRole('row').filter({ hasText: 'backend.os.trivy.json' })).toContainText('53');
  await page.getByRole('link', { name: 'Canary & k6', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Impact de la compression JSON' })).toBeVisible();
  await expect(page.getByText('96.7 %', { exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Résultats de référence k6' })).toBeVisible();
  await expect(page.getByRole('row').filter({ hasText: 'Windows SSH · 20 req/s' }).filter({ hasText: 'Backend' })).toContainText('Échec');
  await page.getByRole('link', { name: 'CI/CD', exact: true }).click();
  await page.getByRole('link', { name: '#9', exact: true }).first().click();
  await expect(page.getByRole('heading', { name: 'Jenkins #9 · SUCCESS' })).toBeVisible();
});

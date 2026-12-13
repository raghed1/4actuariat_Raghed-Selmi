import { randomUUID } from 'node:crypto';
import { expect, test } from '@playwright/test';

test('creates a company and displays it after a reload', async ({ page, request }) => {
  const name = `Entreprise ${randomUUID()}`;
  const address = 'Tunis';
  let companyId: number | undefined;

  try {
    await page.goto('/entreprises');
    await page.getByRole('button', { name: '+ Ajouter' }).click();
    await page.getByPlaceholder("Nom de l'entreprise").fill(name);
    await page.getByPlaceholder('Adresse').fill(address);

    const [response] = await Promise.all([
      page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === '/api/entreprise/add' &&
          response.request().method() === 'POST',
      ),
      page.getByRole('button', { name: 'Enregistrer' }).click(),
    ]);
    expect(response.ok()).toBeTruthy();
    companyId = (await response.json()).id;

    const company = page.getByRole('row').filter({ hasText: name });
    await expect(company).toContainText(address);
    await page.reload();
    await expect(company).toContainText(address);

    await company.getByRole('button', { name: 'Modifier' }).click();
    await page.getByPlaceholder('Adresse').fill('Sfax');
    await page.getByRole('button', { name: 'Mettre à jour' }).click();
    await expect(company).toContainText('Sfax');

    page.once('dialog', dialog => dialog.dismiss());
    await company.getByRole('button', { name: 'Supprimer' }).click();
    await expect(company).toBeVisible();

    page.once('dialog', dialog => dialog.accept());
    await company.getByRole('button', { name: 'Supprimer' }).click();
    await expect(company).toHaveCount(0);
    companyId = undefined;
  } finally {
    if (companyId !== undefined) {
      await request.delete(`/api/entreprise/delete/${companyId}`, { failOnStatusCode: true });
    }
  }
});

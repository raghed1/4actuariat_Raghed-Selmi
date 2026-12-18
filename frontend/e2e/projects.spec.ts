import { randomUUID } from 'node:crypto';
import { expect, test } from '@playwright/test';

test('projects and teams cooperate through the existing public API', async ({ page, request }) => {
  const subject = `Projet ${randomUUID()}`;
  let projectId: number | undefined;
  let teamId: number | undefined;
  let detailId: number | undefined;

  try {
    const project = await request.post('/api/projet/add', { data: { sujet: subject } });
    expect(project.ok()).toBeTruthy();
    projectId = (await project.json()).id;

    const team = await request.post('/api/equipe/add', { data: { nom: subject, specialite: 'DEVOPS' } });
    expect(team.ok()).toBeTruthy();
    teamId = (await team.json()).id;

    const assignment = `/api/equipe/assign-projet/${teamId}/${projectId}`;
    expect((await request.put(assignment)).ok()).toBeTruthy();
    expect((await request.put(assignment)).ok()).toBeTruthy();
    expect((await request.put(`/api/equipe/assign-projet/${teamId}/0`)).status()).toBe(404);

    const detail = await request.post('/api/projet-detaille/add', {
      data: { description: subject, technologie: 'Java', coutProvisoire: 42, dateDebut: '2026-12-14' },
    });
    expect(detail.ok()).toBeTruthy();
    detailId = (await detail.json()).id;
    expect((await request.put(`/api/projet-detaille/assign-projet/${detailId}/${projectId}`)).ok()).toBeTruthy();
    const details = await request.get(`/api/projet-detaille/by-projet/${projectId}`);
    expect(await details.json()).toEqual([expect.objectContaining({ id: detailId, description: subject })]);
    expect((await request.delete(`/api/projet/delete/${projectId}`)).status()).toBe(409);

    await page.goto('/projets');
    await expect(page.getByRole('row').filter({ hasText: subject })).toBeVisible();
    await page.reload();
    await expect(page.getByRole('row').filter({ hasText: subject })).toBeVisible();
  } finally {
    if (detailId !== undefined) await request.delete(`/api/projet-detaille/delete/${detailId}`);
    if (teamId !== undefined) await request.delete(`/api/equipe/delete/${teamId}`);
    if (projectId !== undefined) await request.delete(`/api/projet/delete/${projectId}`);
  }
});

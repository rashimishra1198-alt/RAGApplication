import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';

const ui = process.env.RELEASEGUARD_UI_URL;
if (!ui) throw new Error('Set RELEASEGUARD_UI_URL to the UI connected to the isolated synthetic backend.');

test('upload, analyze, view history, ask a question, and delete', async ({ page }) => {
  const filename = `refund-ui-${randomUUID()}.txt`;
  await page.goto(ui);
  await expect(page.getByRole('heading', { name: 'Dashboard', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Knowledge Base', exact: true }).click();
  await page.getByLabel('Document file').setInputFiles({
    name: filename, mimeType: 'text/plain', buffer: Buffer.from('Duplicate refund requests return HTTP 409.'),
  });
  await page.getByRole('button', { name: 'Upload and index', exact: true }).click();
  await expect(page.getByText('Document indexed successfully.', { exact: true })).toBeVisible();
  try {
    await page.getByRole('button', { name: 'Release Analysis', exact: true }).click();
    await page.getByLabel('Release ID', { exact: true }).fill('UI-REFUND-001');
    await page.getByLabel('Change description', { exact: true }).fill('Change duplicate refund validation');
    await page.getByRole('button', { name: 'Analyze release', exact: true }).click();
    await expect(page.getByTestId('analysis-result')).toBeVisible();
    await expect(page.getByRole('heading', { name: /Supporting evidence/ })).toBeVisible();
    await page.getByRole('button', { name: 'Analysis History', exact: true }).click();
    await expect(page.getByRole('button', { name: 'View UI-REFUND-001', exact: true }).first()).toBeVisible();

    await page.getByRole('button', { name: 'RAG Assistant', exact: true }).click();
    await page.getByLabel('Question', { exact: true }).fill('What happens with duplicate refunds?');
    await page.getByRole('button', { name: 'Ask ReleaseGuard', exact: true }).click();
    await expect(page.locator('.chat-answer')).toContainText('409');
    await expect(page.locator('.chat-answer')).toContainText('[S1]');
  } finally {
    await page.getByRole('button', { name: 'Knowledge Base', exact: true }).click();
    await page.getByRole('button', { name: `Delete ${filename}`, exact: true }).click();
    await page.getByRole('button', { name: 'Confirm deletion', exact: true }).click();
    await expect(page.getByText('Document removed from active retrieval.', { exact: true })).toBeVisible();
  }
});

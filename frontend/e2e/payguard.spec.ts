import { expect, test, type Page } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';

const evidence = resolve(process.env.PAYGUARD_SCREENSHOTS || 'test-results/screenshots');
const stamp = Date.now().toString().slice(-7);

async function signIn(page: Page, role = 'manager') {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Sign in to PayGuard' })).toBeVisible();
  await page.getByLabel('Demo role').selectOption(role);
  await page.getByRole('button', { name: 'Fill demo login' }).click();
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Executive Dashboard' })).toBeVisible();
}

async function capture(page: Page, file: string) {
  await mkdir(evidence, { recursive: true });
  await page.screenshot({ path: resolve(evidence, file), animations: 'disabled', fullPage: true });
}

test('payroll manager imports, investigates, simulates, publishes, reruns and exports', async ({ page }) => {
  await signIn(page);
  await expect(page.getByText('Unresolved exposure', { exact: true })).toBeVisible();
  await capture(page, 'executive-dashboard.png');
  await page.getByRole('button', { name: 'Switch to dark mode' }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect(page.getByText('Unresolved exposure', { exact: true })).toBeVisible();
  await capture(page, 'dashboard-dark.png');
  await page.getByRole('button', { name: 'Switch to light mode' }).click();
  await page.getByRole('link', { name: 'Upload payroll', exact: true }).click();
  await page.getByRole('button', { name: 'Load the 300-record demo' }).click();
  await expect(page.getByText('300 records ·', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Map payroll columns' }).click();
  await expect(page.getByLabel('Employee Id', { exact: true })).toHaveValue('employee_id');
  await page.getByRole('button', { name: 'Validate data' }).click();
  await expect(page.getByRole('heading', { name: 'Validation review' })).toBeVisible();
  await capture(page, 'validation.png');
  await page.getByRole('button', { name: 'Configure analysis' }).click();
  await page.getByLabel('Run label').fill('Browser demo ' + stamp);
  await page.getByRole('button', { name: 'Start analysis' }).click();
  const uploaded = page.getByRole('row', { name: new RegExp('Browser demo ' + stamp) });
  await expect(uploaded.getByText('Completed', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Anomaly Explorer', exact: true }).click();
  await page.getByLabel('Filter severity').selectOption('critical');
  await expect(page.getByRole('row').nth(1)).toContainText('Critical');
  await capture(page, 'anomaly-explorer.png');
  await page.getByRole('button', { name: 'Clear', exact: true }).click();
  await page.getByLabel('Search findings').fill('PF deduction mismatch');
  await page.getByLabel('Search findings').press('Enter');
  await page.getByRole('button', { name: 'PF deduction mismatch', exact: true }).first().click();
  await expect(page.getByRole('heading', { name: 'Finding evidence' })).toBeVisible();
  await page.getByText('Propose a payroll correction').click();
  await page.getByLabel('Reason').fill('Fictional browser test reconciliation ' + stamp);
  await page.getByRole('button', { name: 'Preview impact' }).click();
  await expect(page.getByText('Net effect on selected field', { exact: false })).toBeVisible();
  await capture(page, 'finding-evidence.png');
  await page.getByRole('button', { name: 'Submit for approval' }).click();
  await expect(page.getByText('Pending Approval', { exact: true }).last()).toBeVisible();
  await page.getByRole('button', { name: 'Close panel' }).click();
  await page.getByRole('link', { name: 'Visual Rule Builder', exact: true }).click();
  await page.getByLabel('Rule name').fill('Browser overtime ' + stamp);
  await page.getByLabel('Rule value').first().fill('55');
  await capture(page, 'rule-builder.png');
  await page.getByRole('button', { name: 'Save draft' }).click();
  await expect(page.getByRole('heading', { name: 'Rule Simulator' })).toBeVisible();
  await page.getByRole('button', { name: 'Run simulation' }).click();
  await expect(page.getByRole('heading', { name: 'Simulation results' })).toBeVisible();
  await capture(page, 'rule-simulator.png');
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', { name: 'Publish simulated draft' }).click();
  await expect(page.getByRole('status').getByText(/Rule published/)).toBeVisible();
  await page.getByRole('link', { name: 'Payroll Runs', exact: true }).click();
  await uploaded.getByRole('button', { name: 'Rerun' }).click();
  const rerun = page.getByRole('row', { name: /Rerun.*Active workspace run/ });
  await expect(rerun.getByText('Completed', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'PayGuard Copilot', exact: true }).click();
  await page.getByRole('button', { name: 'How many payroll anomalies were detected?' }).click();
  await expect(page.getByText(/anomaly events across/)).toBeVisible();
  await capture(page, 'copilot.png');
  await page.getByRole('link', { name: 'Audit Reports', exact: true }).click();
  const pdf = page.waitForEvent('download');
  await page.getByRole('heading', { name: 'Executive audit PDF' }).locator('..').getByRole('button', { name: 'Download' }).click();
  expect((await pdf).suggestedFilename()).toMatch(/executive\.pdf$/);
});

test('independent approver reviews a filed adjustment', async ({ page }) => {
  await signIn(page, 'approver');
  await expect(page.getByRole('link', { name: 'Visual Rule Builder', exact: true })).toHaveCount(0);
  await page.getByRole('link', { name: 'Approval Center', exact: true }).click();
  await page.getByRole('button', { name: 'Review', exact: true }).first().click();
  await expect(page.getByText('Fictional browser test reconciliation ' + stamp)).toBeVisible();
  await page.getByLabel('Decision note').fill('Independently verified fictional payroll adjustment');
  await capture(page, 'approval-center.png');
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', { name: 'Approve', exact: true }).click();
  await expect(page.getByText('Correction approved', { exact: true })).toBeVisible();
  await page.getByLabel('Correction status').selectOption('approved');
  await expect(page.getByText('Approved', { exact: true }).last()).toBeVisible();
});

test('mobile navigation keeps the workspace usable', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page);
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await page.getByRole('link', { name: 'Anomaly Explorer', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Anomaly Explorer' })).toBeVisible();
  expect(await page.locator('body').evaluate(body => body.scrollWidth)).toBeLessThanOrEqual(390);
  await capture(page, 'mobile-anomalies.png');
});

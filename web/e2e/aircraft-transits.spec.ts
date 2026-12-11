import { expect, test } from '@playwright/test'

test.use({ serviceWorkers: 'block', viewport: { width: 390, height: 850 } })

test('shows Moon candidates and gates Sun candidates behind the solar acknowledgement', async ({ page }) => {
  const candidate = {
    in_s: 10.2, separation_deg: .02, disk_radius_deg: .25,
    uncertainty_deg: .11, centerline_on_disk: true, point: [90, 45],
  }
  await page.route('**/api/aircraft-transits', route => route.fulfill({ json: {
    available: true, provenance: 'predicted', generated_utc: '2026-12-10T12:00:00Z', horizon_s: 90,
    candidates: [
      { ...candidate, aircraft: 'MOON123', body: 'Moon' },
      { ...candidate, aircraft: 'SUN123', body: 'Sun' },
    ],
    tracks: [{ aircraft: 'MOON123', points: [[87, 44], [90, 45], [93, 46]] }],
    bodies: [{ body: 'Moon', point: [90, 45] }, { body: 'Sun', point: [160, 30] }],
  } }))
  await page.goto('./?source=live#aviation')
  await expect(page.getByText('MOON123 · Moon', { exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: 'All-sky aircraft tracks, north up and east right' })).toBeVisible()
  const sun = page.getByText('SUN123 · Sun', { exact: true })
  await expect(sun).toHaveCount(0)
  await page.getByRole('checkbox', { name: /Show Sun crossings/ }).check()
  await expect(sun).toBeVisible()
})

test('an empty privacy response renders no transit plot', async ({ page }) => {
  await page.route('**/api/aircraft-transits', route => route.fulfill({ status: 204 }))
  await page.goto('./?source=live#aviation')
  await expect(page.getByText('Aircraft forecasts are hidden by station privacy settings.')).toBeVisible()
  await expect(page.getByRole('img', { name: /All-sky aircraft tracks/ })).toHaveCount(0)
})

test('rounded mode explains the exact location requirement and renders no plot', async ({ page }) => {
  const reason = 'Transit forecasts need exact location mode.'
  await page.route('**/api/aircraft-transits', route => route.fulfill({ json: { available: false, reason } }))
  await page.goto('./?source=live#aviation')
  await expect(page.getByText(reason, { exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: /All-sky aircraft tracks/ })).toHaveCount(0)
})

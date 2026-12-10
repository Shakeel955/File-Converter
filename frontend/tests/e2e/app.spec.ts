import path from "node:path";
import { expect, test, type Page, type TestInfo } from "@playwright/test";

const FIX = path.join(__dirname, "fixtures");
const fixture = (name: string) => path.join(FIX, name);

async function expectNoHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow, "page should not scroll horizontally").toBeLessThanOrEqual(1);
}

async function snap(page: Page, info: TestInfo, name: string) {
  await page.screenshot({ path: info.outputPath(`${name}.png`), fullPage: true });
}

/** On small screens editor panels are tabs; open one if the tab list is visible. */
async function openPanel(page: Page, name: string) {
  const tab = page.getByRole("tab", { name });
  if (await tab.isVisible()) await tab.click();
}

const PAGES = ["/", "/tools", "/convert", "/convert/png-to-jpg", "/image-editor", "/pdf-editor", "/help", "/privacy", "/terms"];

test.describe("layout", () => {
  for (const url of PAGES) {
    test(`renders ${url} without horizontal scroll`, async ({ page }, info) => {
      await page.goto(url);
      await expect(page.locator("main")).toBeVisible();
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      // wait for the capability registry to load (no spinner / error)
      await expect(page.getByText("Could not reach the conversion service")).toHaveCount(0);
      await expectNoHorizontalScroll(page);
      await snap(page, info, url === "/" ? "home" : url.slice(1).replaceAll("/", "_"));
    });
  }

  test("unknown tool shows not found", async ({ page }) => {
    await page.goto("/convert/not-a-real-tool");
    await expect(page.getByText(/not (offered|available|found)/i).first()).toBeVisible();
  });

  test("dark mode is optional and remembered", async ({ page }, info) => {
    await page.goto("/");
    const html = page.locator("html");
    await expect(html).toHaveAttribute("data-theme", "light"); // light by default
    await page.getByRole("button", { name: /light and dark mode/i }).click();
    await expect(html).toHaveAttribute("data-theme", "dark");
    await page.reload();
    await expect(html).toHaveAttribute("data-theme", "dark");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expectNoHorizontalScroll(page);
    await snap(page, info, "home-dark");
    await page.getByRole("button", { name: /light and dark mode/i }).click();
    await expect(html).toHaveAttribute("data-theme", "light");
  });

  test("video tools are limited to everyday conversions plus captions", async ({ page }) => {
    await page.goto("/tools?category=video");
    await expect(page.getByText("Add auto captions to video").first()).toBeVisible();
    await expect(page.getByText(/^6 tools found$/)).toBeVisible();
  });

  test("mobile menu works", async ({ page, isMobile }) => {
    test.skip(!isMobile, "mobile only");
    await page.goto("/");
    await page.getByRole("button", { name: /menu/i }).click();
    await page.getByRole("link", { name: "All Tools" }).last().click();
    await expect(page).toHaveURL(/\/tools/);
  });
});

test.describe("converter", () => {
  test("converts PNG to JPG and downloads", async ({ page }, info) => {
    await page.goto("/");
    await page.locator('input[type="file"]').first().setInputFiles(fixture("sample.png"));
    await expect(page.getByText("sample.png")).toBeVisible();
    await page.getByLabel("Convert to").selectOption({ label: "JPG" });
    await page.getByRole("button", { name: /^Convert$/ }).click();
    const dl = page.getByRole("link", { name: /Download sample\.jpg/ }).or(page.getByRole("button", { name: /Download sample\.jpg/ }));
    await expect(dl.first()).toBeVisible();
    await expectNoHorizontalScroll(page);
    await snap(page, info, "converted");
    const [download] = await Promise.all([page.waitForEvent("download"), dl.first().click()]);
    expect(download.suggestedFilename()).toBe("sample.jpg");
  });

  test("tool page converts PDF to text", async ({ page }) => {
    await page.goto("/convert/pdf-to-txt");
    await page.locator('input[type="file"]').first().setInputFiles(fixture("sample.pdf"));
    await page.getByRole("button", { name: /^Convert$/ }).click();
    await expect(page.getByText(/Completed/).first()).toBeVisible();
  });

  test("rejects a renamed executable", async ({ page }) => {
    await page.goto("/");
    await page.locator('input[type="file"]').first().setInputFiles(fixture("fake.pdf"));
    await expect(page.getByText(/executable|not allowed|not accepted/i).first()).toBeVisible();
    await expect(page.getByRole("button", { name: /^Convert$/ })).toBeDisabled();
  });

  test("creates a ZIP from several files", async ({ page }) => {
    await page.goto("/convert/files-to-zip");
    await page.locator('input[type="file"]').first().setInputFiles([fixture("sample.txt"), fixture("sample.csv")]);
    await page.getByRole("button", { name: /Create ZIP \(2 files\)/ }).click();
    await expect(page.getByText(/Completed/).first()).toBeVisible();
  });
});

test.describe("editors", () => {
  test("image editor adds text and exports", async ({ page }, info) => {
    await page.goto("/image-editor");
    await page.locator('input[type="file"]').first().setInputFiles(fixture("sample.jpg"));
    await page.getByRole("button", { name: "Add text" }).click();
    await expectNoHorizontalScroll(page);
    await snap(page, info, "image-editor-loaded");
    await openPanel(page, "Export");
    await page.getByRole("button", { name: /Export & download/ }).click();
    await expect(page.getByText(/Completed/).first()).toBeVisible();
  });

  test("pdf editor adds and replaces text, then exports", async ({ page }, info) => {
    await page.goto("/pdf-editor");
    await page.locator('input[type="file"]').first().setInputFiles(fixture("sample.pdf"));
    const pageImg = page.locator('img[alt^="Page 1 of"]');
    await expect(pageImg).toBeVisible();
    // wait until the page render has loaded: a loading spinner covers the page and swallows clicks
    await expect.poll(() => pageImg.evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth > 0)).toBe(true);
    // add a text box by clicking on the page (retry in case the spinner is still unmounting)
    await expect(async () => {
      await pageImg.locator("..").click({ position: { x: 40, y: 40 } });
      await expect(page.getByRole("button", { name: /^Text box:/ }).first()).toBeVisible({ timeout: 2_000 });
    }).toPass({ timeout: 30_000 });
    // replace an existing span
    await page.getByRole("button", { name: "Edit existing" }).click();
    const span = page.getByRole("button", { name: /^Edit text:/ }).first();
    await expect(span).toBeVisible();
    await span.click();
    await openPanel(page, "Properties");
    await page.getByLabel("Replacement text").fill("Replaced text");
    await page.getByRole("button", { name: "Apply" }).click();
    await expectNoHorizontalScroll(page);
    await snap(page, info, "pdf-editor-loaded");
    await openPanel(page, "Export");
    await page.getByRole("button", { name: /Export edited PDF/ }).click();
    await expect(page.getByText(/Completed/).first()).toBeVisible();
  });
});

import { expect, test } from "@playwright/test";

test("shows the governed agent login", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
  await expect(page.getByText("Approval gates")).toBeVisible();
});

test("navigates between governed workspace sections", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Enter workspace" }).click();

  await expect(
    page.getByRole("heading", { name: "Supervised agent runs" }),
  ).toBeVisible();

  await page.getByRole("button", { name: /Approvals/ }).click();
  await expect(
    page.getByRole("heading", { name: "Approval inbox" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Artifacts" }).click();
  await expect(page.getByRole("heading", { name: "Artifacts" })).toBeVisible();
  await expect(page.getByText("Generated files")).toBeVisible();

  await page.getByRole("button", { name: "Audit trail" }).click();
  await expect(
    page.getByRole("heading", { name: "Audit trail" }),
  ).toBeVisible();
  await expect(page.getByText("Administrator access required")).toBeVisible();
});

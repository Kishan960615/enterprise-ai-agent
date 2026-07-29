import { expect, test } from "@playwright/test";

test("shows the governed agent login", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  await expect(page.getByText("Approval gates")).toBeVisible();
});

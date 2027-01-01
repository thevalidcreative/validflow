import { existsSync, mkdirSync, readdirSync, readFileSync, renameSync, utimesSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";
import { HOME } from "./home";

const DOWNLOADS = join(HOME, "Downloads");
const list = (...p: string[]) => {
  const dir = join(HOME, ...p);
  return existsSync(dir) ? readdirSync(dir).sort() : [];
};
const drop = (name: string, text = name) => writeFileSync(join(DOWNLOADS, name), text);

test.describe.configure({ mode: "serial" });

let errors: string[];
test.beforeEach(({ page }) => {
  errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
});
test.afterEach(() => expect(errors).toEqual([]));

async function open(page: Page, path: string, heading: string | RegExp) {
  await page.goto(`/#${path}`);
  await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
}

test("a first rule: build, preview, save, and a download is sorted", async ({ page }) => {
  await open(page, "/", "Watching Downloads");
  await expect(page.getByText("No rules are switched on")).toBeVisible();

  await page.getByRole("link", { name: "Or build your own" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Bills");
  await page.getByLabel("File types").fill("pdf");
  await expect(page.getByText("Not ready yet.")).toBeVisible(); // no destination yet
  await page.getByLabel("Destination folder").fill("~/Documents/Bills");
  const preview = page.getByRole("region", { name: "Preview" });
  await expect(preview.getByText("1 file matches")).toBeVisible();
  await expect(preview.getByText("old bill.pdf")).toBeVisible();
  expect(list("Documents", "Bills")).toEqual([]); // a preview changes nothing

  await page.getByRole("button", { name: "Save rule" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Rules" })).toBeVisible();

  // The way a browser downloads: a temporary name, then a rename.
  drop("new bill.pdf.crdownload");
  renameSync(join(DOWNLOADS, "new bill.pdf.crdownload"), join(DOWNLOADS, "new bill.pdf"));
  await expect.poll(() => list("Documents", "Bills"), { timeout: 15_000 }).toEqual(["new bill.pdf"]);
  expect(list("Downloads")).toEqual(["notes.txt", "old bill.pdf"]); // existing files wait for a request
});

test("undo one file from the overview", async ({ page }) => {
  await open(page, "/", "Watching Downloads");
  await page.getByRole("button", { name: "Undo new bill.pdf" }).click();
  await expect(page.getByText("1 file put back.")).toBeVisible();
  expect(list("Downloads")).toContain("new bill.pdf");
});

test("organise existing files, leave one out, then undo the batch", async ({ page }) => {
  drop("third bill.pdf");
  drop("keep bill.pdf");
  await expect.poll(() => list("Documents", "Bills").length, { timeout: 15_000 }).toBe(2);
  await open(page, "/activity", "Activity");
  await page.getByRole("button", { name: "Undo third bill.pdf" }).click();
  await expect.poll(() => list("Downloads")).toContain("third bill.pdf");
  await page.getByRole("button", { name: "Undo keep bill.pdf" }).click();
  await expect.poll(() => list("Downloads")).toContain("keep bill.pdf");

  await open(page, "/organise", "Organise existing files");
  await page.getByRole("checkbox", { name: /keep bill/ }).uncheck();
  await page.getByRole("button", { name: "Organise 3 files" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Activity" })).toBeVisible();
  expect(list("Documents", "Bills")).toEqual(["new bill.pdf", "old bill.pdf", "third bill.pdf"]);
  expect(list("Downloads")).toEqual(["keep bill.pdf", "notes.txt"]);
  await page.getByRole("button", { name: "Undo last 3 files" }).click();
  await expect.poll(() => list("Documents", "Bills")).toEqual([]);
  await page.getByLabel("Search activity").fill("third");
  await expect(page.getByText("old bill.pdf")).toBeHidden();
  await expect(page.getByText("third bill.pdf").first()).toBeVisible();
});

test("pause holds new files until sorting resumes", async ({ page }) => {
  await open(page, "/", "Watching Downloads");
  await page.getByLabel("Pause sorting").selectOption("Until I resume");
  await expect(page.getByRole("heading", { level: 1, name: "Paused" })).toBeVisible();
  drop("paused.pdf");
  await expect(page.getByText("1 new file waiting to be sorted.")).toBeVisible();
  await page.getByRole("button", { name: "Resume" }).click();
  await expect.poll(() => list("Documents", "Bills"), { timeout: 15_000 }).toEqual(["paused.pdf"]);
});

test("edit, reorder, switch off and delete rules", async ({ page }) => {
  await open(page, "/rules", "Rules");
  await page.getByRole("button", { name: /^Old installers/ }).click();
  await expect(page.getByLabel("Name", { exact: true })).toHaveValue("Old installers");
  await page.getByRole("button", { name: "Save rule" }).click();
  const rows = page.getByRole("list").filter({ has: page.getByRole("switch") }).getByRole("link");
  await expect(rows).toHaveText(["Bills", "Old installers"]);
  await page.getByRole("button", { name: "Move Old installers up" }).click();
  await expect(rows).toHaveText(["Old installers", "Bills"]);

  const toggle = page.getByRole("switch", { name: "Bills, on or off" });
  await toggle.click();
  await expect(toggle).not.toBeChecked();

  await page.getByRole("link", { name: "Bills" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Bills 2");
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "Keep editing" }).click(); // no silent loss
  await page.getByRole("button", { name: "Save rule" }).click();
  await expect(rows).toHaveText(["Old installers", "Bills 2"]);

  await page.getByRole("button", { name: "Delete Old installers" }).click();
  await page.getByRole("button", { name: "Delete rule" }).click();
  await expect(rows).toHaveText(["Bills 2"]);
});

test("export and import rules", async ({ page }) => {
  await open(page, "/rules", "Rules");
  const waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export" }).click();
  const file = await (await waiting).path();
  expect(JSON.parse(readFileSync(file, "utf8")).rules).toHaveLength(1);
  await page.getByLabel("Rules file").setInputFiles(file);
  await expect(page.getByText("1 rule added, switched off")).toBeVisible();
  const bad = join(HOME, "bad.json");
  writeFileSync(bad, "not json");
  await page.getByLabel("Rules file").setInputFiles(bad);
  await expect(page.getByText("isn’t a ValidFlow rules file")).toBeVisible();
});

test("remove a duplicate, then undo it", async ({ page }) => {
  const mess = join(HOME, "Mess");
  mkdirSync(mess);
  writeFileSync(join(mess, "original.bin"), "x".repeat(4000));
  writeFileSync(join(mess, "copy.bin"), "x".repeat(4000));
  utimesSync(join(mess, "original.bin"), 1.7e9, 1.7e9);
  await open(page, "/cleanup", "Clean up");
  await page.getByLabel("Folder to check").fill(mess);
  await page.getByRole("button", { name: "Find duplicates" }).click();
  await expect(page.getByRole("checkbox", { name: /original\.bin/ })).toBeDisabled(); // one always stays
  await page.getByRole("button", { name: /^Bin 1 copy/ }).click();
  await expect(page.getByText("No duplicates")).toBeVisible();
  expect(list("Mess")).toEqual(["original.bin"]);
  await open(page, "/activity", "Activity");
  await page.getByRole("button", { name: "Undo copy.bin" }).click();
  await expect.poll(() => list("Mess")).toEqual(["copy.bin", "original.bin"]);
  await open(page, "/cleanup", "Clean up");
  await page.getByLabel("Folder to check").fill(mess);
  await page.getByRole("button", { name: "Large and old files" }).click();
  await page.getByLabel("Larger than").selectOption("Any size");
  await page.getByLabel("Not changed for").selectOption("1 year");
  await page.getByRole("button", { name: "Find files" }).click();
  await expect(page.getByText("original.bin")).toBeVisible();
  await expect(page.getByText("copy.bin")).toBeHidden();
});

test("settings are kept, and bad folders are explained", async ({ page }) => {
  await open(page, "/settings", "Settings");
  await page.getByLabel("Folder to watch").fill("~/Nowhere");
  await page.getByRole("button", { name: "Add folder" }).click();
  await expect(page.getByText("That folder can't be found")).toBeVisible();
  await page.getByLabel("Folder to watch").fill("~/Mess");
  await page.getByRole("button", { name: "Add folder" }).click();
  await expect(page.getByRole("switch", { name: "Watch ~/Mess" })).toBeChecked();
  await page.getByRole("switch", { name: "Quiet hours" }).click();
  await page.getByLabel("Quiet hours start").fill("21:30");
  await page.getByLabel("Theme").selectOption("Dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.getByLabel("Quiet hours start")).toHaveValue("21:30");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("switch", { name: "Quiet hours" }).click();
});

test("keyboard: skip link, shortcuts and dialogs", async ({ page }) => {
  await open(page, "/", "Watching");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main")).toBeFocused();
  await page.keyboard.press("Control+3");
  await expect(page.getByRole("heading", { level: 1, name: "Activity" })).toBeVisible();
  await page.keyboard.press("/");
  await expect(page.getByLabel("Search activity")).toBeFocused();
  await page.keyboard.press("Control+2");
  await page.getByRole("button", { name: /^Delete / }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
});

for (const theme of ["light", "dark"]) {
  test(`no accessibility violations, ${theme}`, async ({ page }) => {
    await page.addInitScript((t) => localStorage.setItem("validflow-theme", t), theme);
    const pages: [string, string | RegExp][] = [
      ["/", "Watching"], ["/rules", "Rules"], ["/rules/new", "New rule"], ["/organise", "Organise"],
      ["/activity", "Activity"], ["/cleanup", "Clean up"], ["/settings", "Settings"],
    ];
    for (const [path, heading] of pages) {
      await open(page, path, typeof heading === "string" ? new RegExp(heading) : heading);
      await page.waitForTimeout(600);
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map((v) => `${path} ${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
    }
  });
}

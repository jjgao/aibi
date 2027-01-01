/**
 * A label and a definition that a person types into a session's draft, and evidence for one and for a confirmation (D483), in
 * the browser, on the real server. Held here, and nowhere else: what a browser makes of a text that is pasted or typed, a line
 * break above all, and that the text the confirmation shows is the one the draft then holds, to the byte, and the one a public
 * tool serves; that a text is drawn in the field in the direction in which it is shown; what is in the field when an input
 * method is still composing; and that the browser asks before a page with an unsent text goes, while a lock says that it
 * dropped one and leaves none.
 */
import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, noSecrets, pageTexts, record, SHELL, status, unlock, unlocked } from "./operator-kit";
import { curatorToken, servers } from "./servers";
import { CommandLine, headers, sessionsOf } from "./session-kit";

const DATASET = "amends";
const BASE = `/operator/datasets/${DATASET}`;
const CHANGE = `${BASE}/session/change`;
const NAME = "e2e typing operator";

/** Written by hand from D483, never from the tables the page reads. */
const SAYS = {
  done: "The draft holds the text you typed now, as stated by you. What is published does not change before the session is published.",
  confirmed: "The draft holds what you confirmed as stated by you now. What is published does not change before the session is published.",
  unknown: "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it. Read the dataset again.",
  unmade: "What you typed still stands here, and this page keeps it nowhere else.",
  dropped: "A text that you had typed into a form was not known to be in a draft when this page locked, and it is gone",
  leaving: "What you typed is not known to be in the draft. If you leave this form it is gone: nothing keeps it.",
  code: "Not sent: the text has half a character, or a code that Unicode keeps for no character. The server takes neither.",
} as const;

const { stateOf, ended } = sessionsOf(DATASET);

test.use({
  origin: async ({ bundle }, use) => {
    await use(servers().typed[bundle].origin);
  },
});

const button = (page: Page, name: string): Locator => page.getByRole("button", { name, exact: true });
const shown = (page: Page): Locator => page.locator('section[aria-label="a descriptor of the draft"]');
const form = (page: Page): Locator => page.locator('section[aria-label="a text that you type for the draft"]');
const text = (page: Page): Locator => form(page).getByRole("textbox", { name: /^The new text/u });
const evidence = (page: Page): Locator => form(page).getByRole("textbox", { name: /^Your evidence for it/u });
const confirmation = (page: Page): Locator => page.getByRole("group", { name: /^(?:Change|Confirm) .*\?$/u });
const send = (page: Page): Locator => button(page, "Write this text into the draft");
const SHOW = "Show what this would change…";

interface Held {
  readonly value: unknown;
  readonly entry?: { readonly status: string; readonly by: string; readonly evidence?: string };
}

/** What the draft of the open session holds of a field of the items. */
async function heldOf(request: APIRequestContext, origin: string, pointer: string): Promise<Held | undefined> {
  const { session } = await stateOf(request, origin);
  const answer = await api(request, "GET", `${origin}${BASE}/session/descriptors/items?draft=${session?.draft ?? ""}`, { headers: headers() });
  expect(answer.status()).toBe(200);
  const { fields } = (await answer.json()) as { fields: { pointer: string; held?: Held }[] };
  return fields.find((field) => field.pointer === pointer)?.held;
}

/** From the unlock to the items as the draft holds them, the open session taken over on the way. */
async function atItems(page: Page, origin: string): Promise<void> {
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
  await button(page, `Open ${DATASET}`).click();
  await button(page, `Take over the session of the dataset ${DATASET}…`).click();
  await button(page, "Take over this session").click();
  await page.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
  await button(page, "What the draft holds").click();
  await button(page, "Open items").click();
  await expect(shown(page).locator(".member").first()).toBeVisible();
}

const routes = (): string[] => [BASE, `${BASE}/session/preview`, CHANGE, `${BASE}/session/take-over`];

test.beforeEach(async ({ request, origin, context, watcher }) => {
  await ended(request, origin);
  const line = new CommandLine(origin);
  line.run(["session", "open", DATASET]);
  line.end();
  expectOperator(watcher, origin, [], routes());
  // The browser may abandon a read of the draft, as any operator answer: each names a draft no test knows.
  context.on("request", (sent) => {
    if (sent.method() === "GET" && new URL(sent.url()).pathname.startsWith(`${BASE}/session/`)) {
      watcher.expect(sent.url(), "failed");
    }
  });
});

test.afterEach(async ({ request, origin }) => {
  await ended(request, origin);
});

/** A page of nobody's, whose copy puts any text on the clipboard as it is: a field's own copy would change its line breaks. */
async function clipboard(page: Page): Promise<(copied: string) => Promise<void>> {
  const other = await page.context().newPage();
  await other.evaluate(() => {
    document.body.textContent = "copy";
    document.addEventListener("copy", (event) => {
      event.clipboardData?.setData("text/plain", document.body.dataset["copied"] ?? "");
      event.preventDefault();
    });
  });
  return async (copied) => {
    await other.bringToFront();
    // A lone surrogate reaches no clipboard and no evaluate whole: `String.fromCharCode` makes it in the page.
    await other.evaluate((units) => {
      document.body.dataset["copied"] = String.fromCharCode(...units);
    }, Array.from({ length: copied.length }, (_, at) => copied.charCodeAt(at)));
    await other.keyboard.press("ControlOrMeta+c");
    await page.bringToFront();
  };
}

test("a label and a definition are typed by the keyboard, shown before they are sent as the server read them, and stored, served and attributed as they were shown", async ({ page, context, origin, watcher, request }) => {
  const consoled = consoleOf(page);
  const recorded = record(context);
  await atItems(page, origin);
  await button(page, "Change the label…").press("Enter");
  await expect(form(page).getByRole("heading", { level: 2 })).toBeFocused();
  await expect(form(page)).toContainText("In the draft:");
  expect([await text(page).inputValue(), await evidence(page).inputValue()]).toEqual(["", ""]);
  const LABEL = " Things <b>of note</b>, e\u0301";
  const EVIDENCE = "Seen in\nthe README ";
  await text(page).focus();
  await page.keyboard.type(LABEL);
  await evidence(page).focus();
  await page.keyboard.type(EVIDENCE);
  await button(page, SHOW).press("Enter");
  const asked = confirmation(page);
  await expect(send(page)).toBeVisible();
  for (const words of [LABEL.trim(), "This text begins or ends with a space, a tab or a line break. That is kept.", "Whoever is served this descriptor sees this text and the name below", `operator:${NAME}`]) {
    await expect(asked).toContainText(words);
  }
  expect(await asked.locator("b").count()).toBe(0);
  await expect(text(page)).toBeDisabled();
  const wide = page.viewportSize() ?? { width: 1280, height: 720 };
  await page.setViewportSize({ width: 320, height: wide.height });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await page.setViewportSize(wide);
  await send(page).press("Enter");
  await expect(page.locator(".fate").last().getByRole("status")).toHaveText(SAYS.done);
  const held = await heldOf(request, origin, "/label");
  expect([held?.value, held?.entry?.status, held?.entry?.by, held?.entry?.evidence]).toEqual([LABEL, "asserted", `operator:${NAME}`, EVIDENCE]);
  await button(page, "Back to the descriptor").click();
  await button(page, "Confirm /label with evidence…").click();
  await evidence(page).focus();
  await page.keyboard.type("Seen twice");
  await button(page, SHOW).click();
  await button(page, "Confirm this field in the draft").click();
  await expect(page.locator(".fate").last().getByRole("status")).toHaveText(SAYS.confirmed);
  expect((await heldOf(request, origin, "/label"))?.entry?.evidence).toBe("Seen twice");
  // Whoever asks for the draft is served the text and the name; who asks for the release is not.
  for (const release of ["draft", 1] as const) {
    const answer = await api(request, "POST", `${origin}/api/tools/describe_dataset`, { data: { dataset: DATASET, release } });
    expect(answer.status()).toBe(200);
    const { tables } = (await answer.json()) as { tables: { id: string; descriptor: { label?: string; curation?: Record<string, { by: string }> } }[] };
    const items = tables.find(({ id }) => id === "items");
    expect([items !== undefined, items?.descriptor.label === LABEL, items?.descriptor.curation?.["/label"]?.by === `operator:${NAME}`], String(release)).toEqual([true, release === "draft", release === "draft"]);
  }
  checkCredentials(await recorded.all(), origin, curatorToken());
  await noSecrets(page, consoled, [curatorToken()]);
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0);
  watcher.clean();
});

/** What a field makes of a text, for one that takes a line and for one that takes several: the same where one is given. */
const GIVEN: readonly (readonly [name: string, given: string, line: string, lines?: string])[] = [
  ["a line feed", "a\nb", "a b", "a\nb"],
  ["a carriage return", "a\rb", "a b", "a\nb"],
  ["both", "a\r\nb", "a b", "a\nb"],
  // A field of one line drops what ends the paste, and puts one space for each break before it.
  ["the end of a line at the end", "a\r\n", "a", "a\n"],
  ["empty lines", "a\n\nb\n\n", "a  b", "a\n\nb\n\n"],
  ["the other controls", "a\u000b\u0085\u001bb", "a\u000b\u0085\u001bb"],
  ["the line and paragraph separators", "a\u2028b\u2029c", "a\u2028b\u2029c"],
  ["spaces of other kinds, and at the ends", "\ta\u00a0b\u3000 ", "\ta\u00a0b\u3000 "],
  ["what is not drawn", "\ufeffa\u00adb\u200bc", "\ufeffa\u00adb\u200bc"],
  ["directions", "a\u202eb\u2067c", "a\u202eb\u2067c"],
  ["a letter and its accent", "e\u0301", "e\u0301"],
  ["a pair", "\u{1f468}\u200d\u{1f469}", "\u{1f468}\u200d\u{1f469}"],
  ["the page's own escape, spelled", "a\\u202eb", "a\\u202eb"],
];

for (const [pointer, words] of [["/label", "Change the label…"], ["/definition", "Change the definition…"]] as const) {
  test(`what is pasted for ${pointer} is what the field shows, what the confirmation shows and what the draft holds`, async ({ page, origin, watcher, request }) => {
    test.setTimeout(120_000);
    await atItems(page, origin);
    const copy = await clipboard(page);
    for (const [name, given, line, lines = line] of GIVEN) {
      const wanted = pointer === "/label" ? line : lines;
      await copy(given);
      await button(page, words).click();
      await text(page).focus();
      await page.keyboard.press("ControlOrMeta+v");
      expect(await text(page).evaluate((element) => (element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement ? element.value : null)), name).toBe(wanted);
      const [asked] = await Promise.all([page.waitForRequest(`${origin}${BASE}/session/preview`), button(page, SHOW).click()]);
      expect((asked.postDataJSON() as { edits: unknown }).edits, name).toEqual([{ op: "set", descriptor: "items", pointer, value: wanted }]);
      await send(page).click();
      await expect(page.locator(".fate").last().getByRole("status")).toHaveText(SAYS.done);
      expect((await heldOf(request, origin, pointer))?.value, name).toBe(wanted);
      await page.locator(".fate").last().getByRole("button", { name: "Dismiss this notice" }).click();
      await button(page, "Back to the descriptor").click();
    }
    // Half a character that is pasted is another by then; one that a program puts there is refused, and so is a noncharacter.
    await button(page, words).click();
    await copy("a\uffff");
    await text(page).focus();
    await page.keyboard.press("ControlOrMeta+v");
    await button(page, SHOW).click();
    await expect(form(page).getByRole("alert")).toHaveText(SAYS.code);
    expect(await text(page).evaluate((element) => (element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement ? element.value.charCodeAt(1) : 0))).toBe(0xffff);
    watcher.clean();
  });
}

/** Texts by the direction that a field gives them, that of the first strong letter, on every line; and the confirmation's where
 * it is another: an escape that stands before that letter begins with a letter of its own. */
const DIRECTIONS: readonly (readonly [given: string, direction: string, confirmed?: string])[] = [
  ["\u05e9\u05dc\u05d5\u05dd!", "rtl"],
  ["\u05e9\u05dc\u05d5\u05dd trees\nand trees \u05e9", "rtl"],
  ["12 (\u0634\u062c\u0631)", "rtl"],
  ["trees \u05e9\u05dc\n\u05e9\u05dc\u05d5\u05dd trees", "ltr"],
  ["Pears!", "ltr"],
  ["\t\u05e9\u05dc\u05d5\u05dd", "rtl"],
  ["\u00a0\u05e9\u05dc\u05d5\u05dd", "rtl", "ltr"],
  ["\u200b\u05e9\u05dc\u05d5\u05dd", "rtl", "ltr"],
  ["\u200fPears!", "rtl", "ltr"],
  // After the first strong letter an escape changes nothing.
  ["\u05e9\u05dc\u200f\u05d5\u05dd", "rtl"],
];

test("a text is drawn in one direction in the field and in the confirmation, by its first strong letter, on every line", async ({ page, origin, watcher }) => {
  await atItems(page, origin);
  const directionOf = (at: Locator): Promise<string> => at.evaluate((element) => getComputedStyle(element).direction);
  for (const [words, line] of [["Change the label…", true], ["Change the definition…", false]] as const) {
    await button(page, words).click();
    for (const [given, direction, confirmed = direction] of DIRECTIONS) {
      const typed = line ? given.replace("\n", " ") : given;
      await text(page).fill(typed);
      await evidence(page).fill(given);
      await button(page, SHOW).click();
      // The whole text's own elements, in the exact form: those that hold a word of it.
      const exact = confirmation(page).locator("bdi.data").filter({ hasText: /[\u05d0-\u05ea\u0620-\u064a]{2,}|Pears/u.exec(typed)?.[0] ?? "" });
      await expect(exact.first()).toBeVisible();
      const drawn = await exact.evaluateAll((all) => all.map((element) => getComputedStyle(element).direction));
      expect([drawn.length > 1, ...new Set(drawn)], typed).toEqual([true, confirmed]);
      for (const field of [text(page), evidence(page)]) {
        // `plaintext` would give each line of a field a direction of its own.
        expect([await directionOf(field), await field.evaluate((element) => getComputedStyle(element).unicodeBidi)], typed).toEqual([direction, "isolate"]);
      }
      await button(page, "Change what you typed").click();
    }
    await text(page).fill("");
    await evidence(page).fill("");
    await button(page, "Back to the descriptor").click();
  }
  watcher.clean();
});

test("a text that an input method is still composing is sent as it stands in the field, never as it stood before", async ({ page, origin, watcher }) => {
  await atItems(page, origin);
  await button(page, "Change the label…").click();
  await text(page).focus();
  await page.keyboard.type("ab");
  const input = await page.context().newCDPSession(page);
  await input.send("Input.imeSetComposition", { text: "\u306b\u307b", selectionStart: 2, selectionEnd: 2 });
  await expect(text(page)).toHaveValue("ab\u306b\u307b");
  const [asked] = await Promise.all([page.waitForRequest(`${origin}${BASE}/session/preview`), button(page, SHOW).click()]);
  const [edit] = (asked.postDataJSON() as { edits: { value: string }[] }).edits;
  await expect(text(page)).toHaveValue(edit?.value ?? "none");
  await expect(confirmation(page)).toContainText(edit?.value ?? "none");
  watcher.clean();
});

test("a change that is made while the question at leaving stands: the page goes where the person was going, with the focus, and says that it was made", async ({ page, origin, watcher }) => {
  await atItems(page, origin);
  await button(page, "Change the label…").click();
  await text(page).focus();
  await page.keyboard.type("Pears of the north");
  let answer = (): void => undefined;
  const held = new Promise<void>((resolve) => {
    answer = resolve;
  });
  await page.route(`${origin}${CHANGE}`, async (route) => {
    const response = await route.fetch();
    await held;
    await route.fulfill({ response });
  });
  await button(page, SHOW).click();
  await send(page).click();
  await button(page, "Back to the descriptor").press("Enter");
  await expect(page.getByText(SAYS.leaving)).toBeFocused();
  answer();
  await expect(page.locator(".fate").last().getByRole("status")).toHaveText(SAYS.done);
  await expect(page.getByText(SAYS.leaving)).toHaveCount(0);
  await expect(shown(page).getByRole("heading", { level: 2 })).toBeFocused();
  await expect(shown(page)).toContainText("Pears of the north");
  watcher.clean();
});

test("an unsent text: every way out asks, the browser too; a lost answer leaves it in the form; and a lock says that it is gone, and leaves none of it", async ({ page, origin, watcher }) => {
  await atItems(page, origin);
  // The question goes with the last character that was typed, and takes nothing from the text that comes after it.
  await button(page, "Change the label…").click();
  await text(page).focus();
  await page.keyboard.type("x");
  await button(page, "All datasets").click();
  await expect(page.getByText(SAYS.leaving)).toBeFocused();
  await text(page).focus();
  await page.keyboard.press("Backspace");
  await expect(page.getByText(SAYS.leaving)).toHaveCount(0);
  await page.keyboard.type("Pears of the north");
  await expect(text(page)).toBeFocused();
  await expect(text(page)).toHaveValue("Pears of the north");
  await expect(page.getByText(SAYS.leaving)).toHaveCount(0);
  await button(page, "Back to the descriptor").click();
  await expect(page.getByText(SAYS.leaving)).toBeFocused();
  // A second way out asks again, where a person finds it, and leaving goes there.
  await button(page, "Back to the descriptor").press("Enter");
  await expect(page.getByText(SAYS.leaving)).toBeFocused();
  await button(page, "Leave, and drop what I typed").press("Enter");
  await button(page, "Change the definition…").click();
  await text(page).focus();
  await page.keyboard.type("Quinces of the north");
  await button(page, "All datasets").press("Enter");
  await expect(page.getByText(SAYS.leaving)).toBeFocused();
  await button(page, "Stay here").press("Enter");
  await expect(form(page).getByRole("heading", { level: 2 })).toBeFocused();
  await expect(text(page)).toHaveValue("Quinces of the north");
  const kinds: string[] = [];
  page.on("dialog", (dialog) => {
    kinds.push(dialog.type());
    void dialog.dismiss();
  });
  await page.close({ runBeforeUnload: true });
  await expect.poll(() => kinds).toEqual(["beforeunload"]);
  await expect(text(page)).toHaveValue("Quinces of the north");
  const url = `${origin}${CHANGE}`;
  await page.route(url, async (route) => {
    expect((await route.fetch()).status()).toBe(200);
    await route.abort("connectionreset");
  });
  await button(page, SHOW).click();
  await send(page).click();
  await expect(page.locator(".fate").last().getByRole("status")).toContainText(SAYS.unknown);
  await expect(form(page)).toContainText(SAYS.unmade);
  await expect(text(page)).toHaveValue("Quinces of the north");
  await button(page, "Forget the token").click();
  await expect(status(page)).toHaveText(SHELL.forgotten);
  await expect(page.getByText(SAYS.dropped)).toBeVisible();
  expect((await pageTexts(page)).texts.join("\n")).not.toContain("Quinces");
  watcher.clean();
});

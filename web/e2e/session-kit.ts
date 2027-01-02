/**
 * What the specs of a curation session's writes share (D465, D467, D479): the real command line, with a state of its
 * own, against a test's server; a dataset's state and the audit trail of its sessions, as the server has them;
 * and the end of whatever session a test left.
 */
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

import type { APIRequestContext, Locator } from "@playwright/test";

import { expect } from "./fixtures";
import { api } from "./operator-kit";
import { curatorToken, remember, type Served } from "./servers";

/** The name the command line gives as its operator's: no release and no proposal of a fixture holds it. */
export const CLI = "e2e command line";

const WEB = path.join(import.meta.dirname, "..");
const AIBI = path.join(WEB, "..", "server", ".venv", "bin", "aibi");

/** The real command line, with a state of its own: what a command printed, once it held no secret. */
export class CommandLine {
  private readonly state = mkdtempSync(path.join(os.tmpdir(), "aibi-e2e-cli-"));

  constructor(private readonly origin: string) {}

  /** Run a command, `aibi` left out; `input` is its standard input. */
  tried(args: readonly string[], input = ""): { readonly status: number | null; readonly said: string } {
    const run = spawnSync(AIBI, args, {
      encoding: "utf8",
      input,
      env: { PATH: process.env["PATH"], PYTHONPATH: process.env["PYTHONPATH"], LANG: "C.UTF-8", XDG_STATE_HOME: this.state, AIBI_SERVER: this.origin, AIBI_TOKEN: curatorToken(), AIBI_OPERATOR: CLI },
    });
    const said = `${run.stdout}${run.stderr}`;
    expect(/(?:aibi|ses)_[A-Za-z0-9_-]{43}/u.test(said), "a secret in what the command line prints").toBe(false);
    return { status: run.status, said };
  }

  run(args: readonly string[], input = ""): string {
    const { status, said } = this.tried(args, input);
    expect(status, `aibi ${args.join(" ")}: ${said.slice(0, 500)}`).toBe(0);
    return said;
  }

  /** The command that a listing ends with, for `run`: its last line's words as a shell reads them. It names who asks
   * which server, for whoever pastes it elsewhere (D471); then it is `command`, up to the option whose value is a digest. `back` is which line from
   * the end, where a listing ends with a command for each thing that may be done; no other line is given to a shell. */
  ending(said: string, command: string, back: 1 | 2 = 1): string[] {
    const words = this.last(said, command, back);
    expect(words[3 + command.split(" ").length], said).toMatch(/^sha256:[0-9a-f]{64}$/u);
    return words;
  }

  /** The words of a line that is `command` with what it is given, as `ending` reads it, whatever follows the command. */
  last(said: string, command: string, back: 1 | 2 = 1): string[] {
    const last = said.trimEnd().split("\n").at(-back)?.trim() ?? "";
    const words = execFileSync("/bin/sh", ["-c", `set -- ${last}\nprintf '%s\\0' "$@"`], { encoding: "utf8" }).split("\0");
    const start = ["aibi", "--server", this.origin, "--operator", CLI, ...command.split(" ").slice(1)];
    expect(words.slice(0, start.length), last).toEqual(start);
    return words.slice(1, -1);
  }

  end(): void {
    rmSync(this.state, { recursive: true, force: true });
  }
}

export const headers = (): Record<string, string> => ({ Authorization: `Bearer ${curatorToken()}`, "Aibi-Operator": "e2e" });

export interface State {
  readonly labels: readonly { readonly label: number; readonly manifest: string }[];
  readonly session: { readonly session: number; readonly base: string; readonly draft: string; readonly opened_by: string } | null;
}

/** What the tests ask the server of one dataset, apart from the page. */
export function sessionsOf(dataset: string): {
  readonly stateOf: (request: APIRequestContext, origin: string) => Promise<State>;
  readonly ended: (request: APIRequestContext, origin: string) => Promise<void>;
  readonly trail: (served: Pick<Served, "db">, from?: number) => string[];
} {
  const base = `/operator/datasets/${dataset}`;

  async function stateOf(request: APIRequestContext, origin: string): Promise<State> {
    return (await (await api(request, "GET", `${origin}${base}`, { headers: headers() })).json()) as State;
  }

  /** The session's end, whatever a test left. */
  async function ended(request: APIRequestContext, origin: string): Promise<void> {
    if ((await stateOf(request, origin)).session !== null) {
      const taken = (await (await api(request, "POST", `${origin}${base}/session/take-over`, { headers: headers(), data: {} })).json()) as { handle: string; draft: string };
      remember(taken.handle);
      expect((await api(request, "POST", `${origin}${base}/session/discard`, { headers: headers(), data: { handle: taken.handle, expected: taken.draft } })).status()).toBe(200);
    }
  }

  /** The entries of the server's audit trail for the dataset's sessions, after the first `from`. */
  function trail(served: Pick<Served, "db">, from = 0): string[] {
    const db = new DatabaseSync(served.db, { readOnly: true });
    try {
      return db
        .prepare("SELECT actor, action FROM audit WHERE dataset = ? AND session IS NOT NULL ORDER BY id")
        .all(dataset)
        .slice(from)
        .map((row) => `${String(row["actor"])} ${String(row["action"])}`);
    } finally {
      db.close();
    }
  }

  return { stateOf, ended, trail };
}

/** The commands of the way to the command line that the page shows here, each as a person gives it, but what the
 * command before it printed for it, and the dataset where the page leaves that out (`Ways.tsx`). */
export async function commandsOf(place: Locator): Promise<string[]> {
  const words = await place.locator(".way .command").allTextContents();
  expect(words.length).toBeGreaterThan(0);
  return words.map((one) => one.replace(/\s+/gu, " ").trim());
}

/** The number of the session that a way is of, as its sentence gives it. */
export async function numberOf(place: Locator): Promise<string> {
  const said = (await place.locator(".way").innerText()).replace(/\s+/gu, " ");
  return /Go on only if it is still the one with the number ([0-9]+): /u.exec(said)?.[1] ?? "none";
}

/** Run a way's commands, in order, as its sentence tells: the first shows the session of that `number` open; each with the dataset, which the page gives with it but in the way
 * to change a draft, whose edits come from standard input; and the one that ends the session as the listing before it
 * prints it. */
export function follow(line: CommandLine, commands: readonly string[], dataset: string, number: string): string {
  let printed = "";
  const bare = commands.includes("aibi session change");
  for (const command of commands) {
    const args = [...command.split(" ").slice(1), ...(bare ? [dataset] : [])];
    if (command === "aibi session change") {
      printed = line.run([...args, "-"], JSON.stringify({ edits: [{ op: "set", descriptor: "items", pointer: "/label", value: "By the way it told" }] }));
      continue;
    }
    expect(command.endsWith(` ${dataset}`), command).toBe(!bare);
    const ends = /^aibi session (publish|discard) /u.exec(command);
    if (ends !== null) {
      // A listing ends with the command that publishes the draft and, after it, the one that discards it.
      printed = line.run(line.ending(printed, `${command} --state`, ends[1] === "publish" ? 2 : 1));
    } else {
      printed = line.run(args);
    }
    if (command.startsWith("aibi status")) {
      expect(printed).toContain(`  session ${number}, opened by `);
    }
  }
  return printed;
}

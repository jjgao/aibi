/**
 * The datasets and their releases (D462, R96), over the states the server can send (`DatasetState`,
 * `core/schema/operator.py`), enumerated here: releases none, published, withdrawn, both; the latest
 * one or none; a session open or not. The list offers "Open" and the dataset's id alone; a dataset's own state offers its
 * queue where a release is published, and its queue as of each published release, and what withdrawing each would change
 * (D490), but while a session is open.
 *
 * Mutants: a withdrawn-only dataset left out, or offered a queue; a status swapped, or an unknown one
 * read as published; the latest release taken from the list and not from `latest`; the session, or who
 * opened it, dropped; a queue or a withdrawal offered in the list; a withdrawal offered while a session is open, or of a
 * withdrawn release; an id the grammar refuses offered "Open"; the wrong
 * release handed on; the latest release or the session inside the paged part.
 */
import { describe, expect, it } from "vitest";

import type { OpenSession, ReleaseLabel } from "../../src/api/reads";
import { boxText } from "../../src/api/box";
import { Dataset, Datasets, Session } from "../../src/operator/Datasets";
import { bare, boxed, buttons, DATASETS, press, said } from "./operator-support";
import { render } from "./render";

const manifest = (label: number): string => `sha256:${String(label % 10).repeat(64)}`;
const release = (label: number, status: string) => ({ label, manifest: manifest(label), status });
const SESSION = { session: 5, base: manifest(1), draft: manifest(2), opened_by: "operator:Ada Lovelace" };

const LABELS = [[], [release(1, "published")], [release(1, "withdrawn")], [release(1, "withdrawn"), release(2, "published")], [release(1, "published"), release(2, "published"), release(3, "withdrawn")]] as const;
const LATEST = [null, 1, null, 2, 2] as const;

/** Every state: each list of releases, with a session and without. */
const STATES = LABELS.flatMap((labels, index) => [null, SESSION].map((session) => ({ dataset: `d${String(index)}`, latest: LATEST[index] ?? null, labels, session })));

type State = (typeof STATES)[number];

const latestWords = (state: State): string => (state.latest === null ? "No published release." : `Latest published release: @${String(state.latest)}`);
const sessionWords = (state: State): string =>
  state.session === null ? "No open session." : "Open session 5, opened by operator:Ada Lovelace. Imports into this dataset and withdrawals of its releases wait until the session ends.";
/** What a dataset's own state offers of its session, one this page does not hold (D465), or, where none is open, one from its latest release (D467). */
const actsWords = (state: State): string => (state.session === null ? (state.latest === null ? "" : `Open a curation session on the dataset ${state.dataset}…`) : `What the draft changes What the draft holds Take over the session of the dataset ${state.dataset}…`);
const releaseWords = (state: State, offers: boolean): string =>
  state.labels.length === 0
    ? "No release."
    : state.labels.toReversed().map((one) => `@${String(one.label)} ${one.status} · manifest ${one.manifest}${offers && one.status === "published" ? `Queue as of release @${String(one.label)}${state.session === null ? `Withdraw release @${String(one.label)}…` : ""}` : ""}`).join("");

describe("the datasets", () => {
  it("R96: every dataset is shown with its releases, the latest published one or that there is none, and its open session, as data", async () => {
    expect.hasAssertions();
    const opened: string[] = [];
    const page = await render(
      <Datasets
        answer={boxed("datasets", JSON.stringify({ datasets: STATES }))}
        unlisted={null}
        onOpen={(dataset) => {
          opened.push(dataset);
        }}
      />,
    );
    const entries = [...page.container.querySelectorAll(".dataset")];
    expect(entries).toHaveLength(STATES.length);
    for (const [index, state] of STATES.entries()) {
      const entry = entries[index] ?? document.body;
      expect(said(entry)).toBe(bare(`${state.dataset} ${latestWords(state)} Open ${state.dataset} ${sessionWords(state)} ${releaseWords(state, false)}`));
      expect([...entry.querySelectorAll("button")].map((button) => button.textContent)).toEqual([`Open ${state.dataset}`]);
      await press(entry, `Open ${state.dataset}`);
    }
    expect(opened).toEqual(STATES.map(({ dataset }) => dataset));
    page.unmount();
  });

  it("a dataset's own state offers its queue where a release is published, and its queue as of each published one and, with no session open, what withdrawing it would change, handing on that release", async () => {
    for (const state of STATES) {
      const queues: (ReleaseLabel | "latest")[] = [];
      const withdrawn: ReleaseLabel[] = [];
      const changes: OpenSession[] = [];
      const holds: OpenSession[] = [];
      const boxedState = boxed("dataset_state", JSON.stringify(state));
      const page = await render(
        <Dataset
          state={boxedState}
          onQueue={() => {
            queues.push("latest");
          }}
          onQueueAt={(label) => {
            queues.push(label);
          }}
          onWithdraw={(label) => {
            withdrawn.push(label);
          }}
          onChanges={(session) => {
            changes.push(session);
          }}
          onHolds={(session) => {
            holds.push(session);
          }}
        />,
      );
      const action = state.latest === null ? "Without one there is no curation queue." : "Queue";
      expect(said(page.container)).toBe(bare(`${state.dataset} ${latestWords(state)} ${action} ${sessionWords(state)} ${actsWords(state)} ${releaseWords(state, true)}`));
      const published = boxedState.labels.filter((_, index) => state.labels[index]?.status === "published").toReversed();
      state.labels.forEach(({ label, status }) => {
        expect(buttons(page.container, `Queue as of release @${String(label)}`)).toHaveLength(status === "published" ? 1 : 0);
      });
      for (const button of page.container.querySelectorAll("button")) {
        button.click();
      }
      expect(queues).toEqual([...(state.latest === null ? [] : ["latest" as const]), ...published]);
      published.forEach((label, index) => {
        expect(queues[index + 1]).toBe(label);
      });
      const offered = state.session === null ? published : [];
      expect(withdrawn).toHaveLength(offered.length);
      offered.forEach((label, index) => {
        expect(withdrawn[index]).toBe(label);
      });
      // What the open session's draft changes is asked of the state's own session (D465).
      expect(changes).toEqual(boxedState.session === null ? [] : [boxedState.session]);
      expect(changes[0] ?? null).toBe(boxedState.session);
      // So is what it holds (D480).
      expect(holds).toHaveLength(changes.length);
      expect(holds[0] ?? null).toBe(boxedState.session);
      page.unmount();
    }
  });

  it("shows a status it does not know as data, and offers nothing for it", async () => {
    const state = boxed("dataset_state", JSON.stringify(STATES[4]));
    for (const status of ["Published", "published ", "retired", ""]) {
      const page = await render(<Dataset state={{ ...state, labels: state.labels.map((label) => ({ ...label, status: boxText(status) })) }} onQueue={() => undefined} onQueueAt={() => undefined} onWithdraw={() => undefined} onChanges={() => undefined} onHolds={() => undefined} />);
      expect(said(page.container)).toContain(bare(`@1 status not known to this page: ${status} · manifest ${manifest(1)}`));
      expect([...page.container.querySelectorAll("button")].filter((button) => /^(Queue|Withdraw)/u.test(button.textContent))).toHaveLength(0);
      page.unmount();
    }
  });

  it("offers no Open for an id this page cannot ask for, and says why", async () => {
    const answer = boxed("datasets", JSON.stringify({ datasets: [{ ...STATES[0], dataset: "../d?x" }] }));
    const page = await render(<Datasets answer={answer} unlisted={null} onOpen={() => undefined} />);
    expect(said(page.container)).toContain(bare("../d?x No published release. This dataset's id is not one this page can ask for, so it cannot be opened here."));
    expect([...page.container.querySelectorAll("button")].map((one) => one.textContent)).toEqual(["Import a file as a new dataset…"]);
    page.unmount();
  });

  it("shows 100 datasets and 100 releases a step, the newest first, a dataset's latest release and session always", async () => {
    const labels = Array.from({ length: 150 }, (_, index) => release(index + 1, index === 149 ? "published" : "withdrawn"));
    const many = { dataset: "many", latest: 150, labels, session: SESSION };
    const page = await render(<Dataset state={boxed("dataset_state", JSON.stringify(many))} onQueue={() => undefined} onQueueAt={() => undefined} onWithdraw={() => undefined} onChanges={() => undefined} onHolds={() => undefined} />);
    expect(page.container.querySelectorAll(".release")).toHaveLength(100);
    // A notice has a person look for a release's manifest in this list: the latest one's is on its first step (D479).
    expect(said(page.container.querySelector(".release") ?? page.container)).toContain(bare(`@150 published · manifest ${labels[149]?.manifest ?? "none"}`));
    expect(said(page.container)).toContain(bare("Latest published release: @150 Queue Open session 5, opened by operator:Ada Lovelace."));
    await press(page.container, "Show 100 more releases of many");
    const order = [...page.container.querySelectorAll(".release")].map((one) => Number(/^@(\d+)/.exec(said(one))?.[1]));
    expect(order).toEqual(labels.map(({ label }) => label).reverse());
    page.unmount();
    const listed = await render(<Datasets answer={boxed("datasets", JSON.stringify({ datasets: Array.from({ length: 101 }, (_, index) => ({ ...STATES[0], dataset: `d${String(index)}` })) }))} unlisted={null} onOpen={() => undefined} />);
    expect(listed.container.querySelectorAll(".dataset")).toHaveLength(100);
    await press(listed.container, "Show 100 more datasets");
    expect(listed.container.querySelectorAll(".dataset")).toHaveLength(101);
    listed.unmount();
  });

  it("says that there is no dataset, and shows the server's own list", async () => {
    const none = await render(<Datasets answer={boxed("datasets", '{"datasets":[]}')} unlisted={null} onOpen={() => undefined} />);
    expect(none.words()).toBe("Import a file as a new dataset … No dataset.");
    none.unmount();
    const page = await render(<Datasets answer={boxed("datasets", DATASETS)} unlisted={null} onOpen={() => undefined} />);
    expect(said(page.container)).toContain(bare("d Latest published release: @2 Open d"));
    expect(said(page.container)).toContain(bare("opened by operator:Ada Lovelace"));
    page.unmount();
  });

  it("the session alone is the session's words and nothing else of the state", async () => {
    for (const state of STATES) {
      const page = await render(<Session state={boxed("dataset_state", JSON.stringify(state))} />);
      expect(said(page.container)).toBe(bare(sessionWords(state)));
      page.unmount();
    }
  });
});

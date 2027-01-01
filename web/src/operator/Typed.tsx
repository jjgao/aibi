/**
 * The edits of a session's draft that a person types (D483; D427's R87f): a label or a definition, with evidence or none,
 * and the evidence of a confirmation (`Evidence`). It is the only module that asks what a typed text would change, by the
 * read seam (`readText`, `readEdit`), and it sends nothing: the server's answer is shown, and its button offered, by
 * `Edits.tsx`'s one confirmation.
 *
 * **What is typed is the person's own text.** The value the draft holds now stands above the field, and is never put into it:
 * a field would draw it raw. The page changes nothing of what is typed, and says beside each field what the browser makes of
 * a line break. What the server would refuse whatever the draft holds is said here and not sent (`refusesText`). What the
 * draft would keep is shown from the server's own reading of it, never from the field, which stands still meanwhile: so no
 * answer stands beside another text than the one it is of.
 *
 * **No typed text is lost without a word.** It stays in the form after a refusal, after a cancel and after an outcome that is
 * not known, and goes once the server says that it is in the draft. Until then `onUnsent` tells the screens, which ask
 * before they leave (`Leave`), and `Keeps` the write seam, by which the browser asks before the page goes and a lock says what
 * it dropped (`LockedFate.tsx`). It is kept nowhere but in this component's state.
 */
import { type ReactElement, useState } from "react";

import type { ServerText } from "../api";
import { heldAt, readEdit, type ReadAnswer, type ReadOutcome, readText, refusesText, type ShownDescriptor, type ShownField } from "../api/reads";
import { loader, type Store } from "../catalogue/load";
import { Lined } from "../layout/Block";
import { Field, TextArea, type Typed, UNTYPED } from "../layout/Field";
import { keyOf } from "../layout/key";
import { Side } from "./Changes";
import { Edit, WORDS as EDIT } from "./Edits";
import { Keeps, useHeld, useSending } from "./Fate";
import { Heading, Line, Press } from "./Focus";
import { Way } from "./Ways";

/** What is typed: a text for the label or the definition, or the evidence of a confirmation of a field. */
export type Typing = { readonly op: "set"; readonly pointer: "/label" | "/definition" } | { readonly op: "confirm"; readonly field: ShownField };

type Preview = ReadAnswer<"edits_preview">;

/** The fixed words. */
export const WORDS = {
  "/label": "the label",
  "/definition": "the definition",
  evidence: "with evidence",
  none: "The draft holds no value here now.",
  text: "The new text",
  line: "One line: for a line break that you paste, the browser puts a space or nothing.",
  lines: "It can have several lines: each line break is kept as a line feed.",
  given: "Your evidence for it, if you give any",
  needed: "Your evidence for it",
  copied: "A text copied from this page is not always the same text: what is shown as an escape is copied as plain characters. A text with such characters is best given at the command line.",
  seen: "Whoever asks for the draft sees it from the moment it is written, and every reader once the draft is published, with the name you unlocked this page with. They can see your evidence too.",
  kept: "What you type is kept by this form alone, until you leave the form or the page. It is gone too when this page locks: after ten minutes without a key, a click, the wheel, a touch or a change in a field; as soon as the server takes your token no more; and at once if you press Forget the token.",
  show: "Show what this would change",
  back: "Change what you typed",
  made: "What you typed is in the draft, so the form is empty. Go back to the descriptor to go on.",
  unmade: "The notice at the top of these screens says what became of this. What you typed still stands here, and this page keeps it nowhere else.",
  lost: "This page does not hold the session at this draft any more, so what you typed cannot be sent from here. Copy it before you leave this form, then read the dataset again.",
  leaving: "What you typed is not known to be in the draft. If you leave this form it is gone: nothing keeps it.",
  leave: "Leave, and drop what I typed",
  stay: "Stay here",
} as const;

/** Why a text is not sent: fixed. */
export const NO_TEXT = {
  composing: "Not sent: the last characters are still being composed. Finish them first.",
  empty: { "/label": "Not sent: a label cannot be empty.", "/definition": "Not sent: the text is empty. To take the definition out, remove it from the descriptor's own page.", evidence: "Not sent: give your evidence, or confirm the field without any from the descriptor's own page." },
  long: { "/label": "Not sent: a label has at most 4,096 characters.", "/definition": "Not sent: a definition has at most 10,000 characters.", evidence: "Not sent: evidence has at most 10,000 characters." },
  code: "Not sent: the text has half a character, or a code that Unicode keeps for no character. The server takes neither.",
  secret: "Not sent: the text has the form of a curator token or a session's handle, which must never stand in a draft.",
} as const;

type Why = "composing" | { readonly why: NonNullable<ReturnType<typeof refusesText>>; readonly of: Parameters<typeof refusesText>[0] };

/** Why, in words. */
function whyOf(why: Why) {
  if (why === "composing") {
    return NO_TEXT.composing;
  }
  return why.why === "empty" || why.why === "long" ? NO_TEXT[why.why][why.of] : NO_TEXT[why.why];
}

/** What is typed, and of what: the place's heading. */
export function TypedOf({ typing, descriptor, dataset }: { readonly typing: Typing; readonly descriptor: ServerText; readonly dataset: ServerText }): ReactElement {
  return (
    <>
      {EDIT[typing.op]} {typing.op === "set" ? WORDS[typing.pointer] : <Lined value={typing.field.pointer} whole />} {EDIT.of} <Lined value={descriptor} whole /> {EDIT.in}{" "}
      <Lined value={dataset} whole />
      {typing.op === "set" ? null : <>, {WORDS.evidence}</>}
    </>
  );
}

/** Asks whether to leave a form that holds a typed text: what would be lost, and the two ways. */
export function Leave({ onLeave, onStay }: { readonly onLeave: () => void; readonly onStay: () => void }): ReactElement {
  return (
    <div className="asking" role="group" aria-label={WORDS.leave}>
      <Line>{WORDS.leaving}</Line>
      <p>
        <button type="button" onClick={onStay}>
          {WORDS.stay}
        </button>{" "}
        <button type="button" onClick={onLeave}>
          {WORDS.leave}
        </button>
      </p>
    </div>
  );
}

/** What shows a read and what became of it. */
export type Reading = (store: Store<ReadOutcome<Preview>>, show: (preview: Preview) => ReactElement, onAgain: () => void) => ReactElement;

/** What a form's edit would change, under the form, with the way back to it (`children`), gone while the edit is out. */
export function Would({
  of,
  store,
  read,
  name,
  onBack,
  onAgain,
  onSent,
  children,
}: {
  readonly of: ServerText;
  readonly store: Store<ReadOutcome<Preview>>;
  readonly read: Reading;
  readonly name: "what the typed text would change" | "what the key would change";
  readonly onBack: () => void;
  readonly onAgain: () => void;
  readonly onSent: (made: boolean) => void;
  readonly children: string;
}): ReactElement {
  const out = useSending(of);
  return (
    <section aria-label={name}>
      <Heading level={3} taken>
        {WORDS.show}
      </Heading>
      {out ? null : (
        <p>
          <button type="button" onClick={onBack}>
            {children}
          </button>
        </p>
      )}
      {read(store, (preview) => <Edit preview={preview} onCancel={onBack} onSent={onSent} />, onAgain)}
    </section>
  );
}

/** The form, and under it what the text would change. `read` shows a read and what became of it; `onUnsent` is told whether
 * the form holds a text that is not known to be in the draft, as the fields change, and `onMade` that the draft has it. */
export function TypedForm({
  shown,
  typing,
  read,
  onUnsent,
  onMade,
}: {
  readonly shown: ShownDescriptor;
  readonly typing: Typing;
  readonly read: Reading;
  readonly onUnsent: (unsent: boolean) => void;
  readonly onMade: () => void;
}): ReactElement {
  const [text, setText] = useState<Typed>(UNTYPED);
  const [evidence, setEvidence] = useState<Typed>(UNTYPED);
  const [composing, setComposing] = useState(false);
  const [asked, setAsked] = useState<{ readonly by: number; readonly store: Store<ReadOutcome<Preview>> } | null>(null);
  const [ended, setEnded] = useState<"made" | "unmade" | null>(null);
  const [why, setWhy] = useState<Why | null>(null);
  const [tries, setTries] = useState(0);
  const held = useHeld(shown);
  const setting = typing.op === "set";
  const now = setting ? heldAt(shown, typing.pointer) : typing.field;
  const typed = (next: { readonly text: Typed; readonly evidence: Typed }): void => {
    setText(next.text);
    setEvidence(next.evidence);
    onUnsent(next.text !== UNTYPED || next.evidence !== UNTYPED);
  };
  const refused = (): Why | null => {
    if (composing) {
      return "composing";
    }
    const found = setting ? refusesText(typing.pointer, text) : null;
    const other = setting && evidence === UNTYPED ? null : refusesText("evidence", evidence);
    return found !== null && setting ? { why: found, of: typing.pointer } : other === null ? null : { why: other, of: "evidence" };
  };
  const ask = (): void => {
    const given = evidence === UNTYPED ? null : evidence;
    setEnded(null);
    setAsked((before) => ({ by: (before?.by ?? 0) + 1, store: loader(() => (setting ? readText(typing.pointer, shown, text, given) : readEdit("confirm", shown, typing.field, given))) }));
  };
  const back = (): void => {
    setAsked(null);
    setTries((before) => before + 1);
  };
  if (ended === "made") {
    return <p className="state">{WORDS.made}</p>;
  }
  return (
    <Keeps holds={text !== UNTYPED || evidence !== UNTYPED}>
      {now?.held === undefined ? <p>{WORDS.none}</p> : <Side title="In the draft:" side={now.held} />}
      <fieldset
        className="asking"
        aria-label="what you type"
        onCompositionStart={() => {
          setComposing(true);
        }}
        onCompositionEnd={() => {
          setComposing(false);
        }}
      >
        <fieldset className="fields" disabled={asked !== null}>
          {setting ? (
            typing.pointer === "/label" ? (
              <Field
                value={text}
                onChange={(next) => {
                  typed({ text: next, evidence });
                }}
              >
                {WORDS.text}. {WORDS.line}
              </Field>
            ) : (
              <TextArea
                value={text}
                onChange={(next) => {
                  typed({ text: next, evidence });
                }}
              >
                {WORDS.text}. {WORDS.lines}
              </TextArea>
            )
          ) : null}
          <TextArea
            value={evidence}
            onChange={(next) => {
              typed({ text, evidence: next });
            }}
          >
            {setting ? WORDS.given : WORDS.needed}. {WORDS.lines}
          </TextArea>
        </fieldset>
        <p>{WORDS.seen}</p>
        <p>{WORDS.kept}</p>
        <p>{WORDS.copied}</p>
        <Way to="change" session={shown.session} />
        {ended === "unmade" ? <p className="state">{WORDS.unmade}</p> : null}
        {held ? null : <p className="state">{WORDS.lost}</p>}
        {asked === null && held ? (
          <p>
            <Press
              key={keyOf(tries)}
              taken={tries > 0}
              onPress={() => {
                const found = refused();
                setWhy(found);
                if (found === null) {
                  ask();
                } else {
                  setTries((before) => before + 1);
                }
              }}
            >
              {WORDS.show}…
            </Press>
          </p>
        ) : null}
        {asked !== null || why === null ? null : (
          <p role="alert" key={keyOf(tries)}>
            {whyOf(why)}
          </p>
        )}
      </fieldset>
      {asked === null ? null : (
        <Would
          key={keyOf(asked.by)}
          of={shown.descriptor}
          store={asked.store}
          read={read}
          name="what the typed text would change"
          onBack={back}
          onAgain={ask}
          onSent={(made) => {
            setEnded(made ? "made" : "unmade");
            setWhy(null);
            setAsked(null);
            // Nobody pressed the button that comes back: the focus stays with the notice, or the question at leaving.
            setTries(0);
            if (made) {
              setText(UNTYPED);
              setEvidence(UNTYPED);
              onMade();
            }
          }}
        >
          {WORDS.back}
        </Would>
      )}
    </Keeps>
  );
}

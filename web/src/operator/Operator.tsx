/** The operator entry's screen (D412, D423, D462, D464): what became of the writes sent before a lock, the
 * token's shell and, while it is unlocked, the screens it mounts; the client the shell drives is
 * `src/api/operator.ts`'s, which no screen is given. */
import { Curation } from "./Curation";
import { LockedFates } from "./LockedFate";
import { Shell } from "./Shell";

export function Operator() {
  return (
    <main>
      <h1>aibi operator</h1>
      <LockedFates />
      <Shell>
        <Curation />
      </Shell>
      <p>
        <a href="/" rel="noopener noreferrer">
          The catalogue
        </a>
      </p>
    </main>
  );
}

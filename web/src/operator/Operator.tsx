/** The operator entry's screen (D412, D423, D462): the token's shell and, while it is unlocked, the
 * read-only screens it mounts; the client the shell drives is `src/api/operator.ts`'s, which no screen
 * is given. */
import { Curation } from "./Curation";
import { Shell } from "./Shell";

export function Operator() {
  return (
    <main>
      <h1>aibi operator</h1>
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

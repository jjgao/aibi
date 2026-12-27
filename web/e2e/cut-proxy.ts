/**
 * What lies between a page and its server, and cuts a connection (D477): a TCP proxy on the loopback address
 * alone, made in a test's own code. It counts what reaches it, since the browser sends a write again by itself
 * and shows the page, and Playwright, one request and the last answer.
 *
 * A connection of the browser's stays open here whatever the server does with its own, so that the next write
 * goes out on one that was used before: the browser sends a write again on such a connection alone. The request's
 * head names the proxy's address (`Host`, `Origin`, `Referer`), which is written over with the server's own.
 */
import http from "node:http";
import net from "node:net";

/** Where the next `POST` to a path is cut, once: before it reaches the server (`idle`, as a connection closed
 * while it was unused), or once the server has answered it, whose answer is not given on; `drained`, once the
 * operator's rate of this address is used up too; `running`, a moment after it was given on whole, while the server
 * is at it: the server keeps its connection and answers it, to nobody. */
export type Cut = "idle" | "answered" | "drained" | "running";

/** How long a `running` one is left with the server: long enough to have arrived, and less than an import takes. */
const RUNNING_MS = 150;

/** When something is done as a `POST` passes, once: a megabyte into its body; as the server's answer to it came and is
 * not given on yet; or as it came itself and is not given on yet. */
export type Moment = "sending" | "answered" | "arrived";

/** How far into a body `sending` is. */
const INTO_BYTES = 1024 * 1024;

export class CutProxy {
  /** The statuses the server gave to each `POST` that reached this proxy, in order; `null`, it was never given on. */
  readonly posts: (number | null)[] = [];
  private armed: { readonly path: string; readonly how: Cut } | null = null;
  private due: { readonly path: string; readonly moment: Moment; readonly act: () => void } | null = null;
  private readonly open = new Set<net.Socket>();

  private constructor(
    private readonly server: net.Server,
    private readonly port: number,
    private readonly credentials: Readonly<Record<string, string>>,
  ) {}

  /** A proxy to the server at `port`; `credentials` are the operator's, to use its rate up with. */
  static async to(port: number, credentials: Readonly<Record<string, string>>): Promise<CutProxy> {
    const server = net.createServer();
    await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", () => { resolve(); }));
    const proxy = new CutProxy(server, port, credentials);
    server.on("connection", (client) => { proxy.join(client); });
    return proxy;
  }

  get origin(): string {
    const address = this.server.address();
    return `http://127.0.0.1:${String(typeof address === "object" ? address?.port : 0)}`;
  }

  /** Cut the next `POST` to this path. */
  cut(path: string, how: Cut): void {
    this.posts.length = 0;
    this.armed = { path, how };
  }

  /** Do something at a moment of the next `POST` to this path, while nothing is given on. */
  at(path: string, moment: Moment, act: () => void): void {
    this.due = { path, moment, act };
  }

  async end(): Promise<void> {
    for (const socket of this.open) {
      socket.destroy();
    }
    await new Promise<void>((resolve) => this.server.close(() => { resolve(); }));
  }

  private kept(socket: net.Socket): net.Socket {
    this.open.add(socket);
    socket.on("close", () => this.open.delete(socket));
    socket.on("error", () => undefined);
    return socket;
  }

  private join(client: net.Socket): void {
    this.kept(client);
    let upstream: net.Socket | null = null;
    // The `POST` that waits for its status, by its place in `posts`; and whether its answer is cut, and how.
    let waits: number | null = null;
    let cutting: Cut | null = null;
    let left = false;
    // What is to be done as the `POST` under way passes, and how much of it has.
    let due: { readonly moment: Moment; readonly act: () => void } | null = null;
    let passed = 0;
    const acts = (moment: Moment): void => {
      if (due?.moment === moment) {
        const { act } = due;
        due = null;
        act();
      }
    };
    const up = (): net.Socket => {
      const made = this.kept(net.connect(this.port, "127.0.0.1"));
      made.on("data", (chunk: Buffer) => {
        const status = /^HTTP\/1\.1 (\d{3})/u.exec(chunk.toString("latin1"))?.[1];
        if (waits !== null && status !== undefined) {
          this.posts[waits] = Number(status);
          waits = null;
          acts("answered");
        }
        if (left) {
          return;
        }
        if (cutting === null) {
          client.write(chunk);
          return;
        }
        const how = cutting;
        cutting = null;
        made.removeAllListeners("data");
        void (how === "drained" ? this.drained() : Promise.resolve()).then(() => client.resetAndDestroy());
      });
      return made;
    };
    client.on("data", (chunk: Buffer) => {
      const head = /^(GET|POST) (\S+) HTTP\/1\.1\r\n/u.exec(chunk.toString("latin1"));
      passed = head === null ? passed + chunk.length : 0;
      if (head?.[1] === "POST") {
        waits = this.posts.push(null) - 1;
        due = null;
        if (this.due !== null && this.due.path === head[2]) {
          ({ due } = this);
          this.due = null;
        }
        acts("arrived");
        if (this.armed !== null && this.armed.path === head[2]) {
          const { how } = this.armed;
          this.armed = null;
          if (how === "idle") {
            client.resetAndDestroy();
            return;
          }
          if (how === "running") {
            left = true;
            setTimeout(() => client.resetAndDestroy(), RUNNING_MS);
          } else {
            cutting = how;
          }
        }
      }
      if (passed >= INTO_BYTES) {
        acts("sending");
      }
      if (upstream === null || upstream.destroyed || upstream.readableEnded) {
        upstream = up();
      }
      upstream.write(head === null ? chunk : Buffer.from(chunk.toString("latin1").replaceAll(this.origin.slice("http://".length), `127.0.0.1:${String(this.port)}`), "latin1"));
    });
    client.on("close", () => {
      if (!left) {
        upstream?.destroy();
      }
    });
  }

  /** Ask the server until it refuses for the operator's rate. */
  private async drained(): Promise<void> {
    for (let asked = 0; asked < 500; asked += 1) {
      const status = await new Promise<number | undefined>((resolve, reject) => {
        http
          .get({ host: "127.0.0.1", port: this.port, path: "/operator/csrf", headers: this.credentials }, (answer) => {
            answer.resume();
            answer.on("end", () => { resolve(answer.statusCode); });
          })
          .on("error", reject);
      });
      if (status === 429) {
        return;
      }
    }
    throw new Error("The operator's rate was not used up");
  }
}

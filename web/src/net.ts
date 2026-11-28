// WebSocket client: request/reply ops plus server-pushed JSON and binary frames.

type Handler = (msg: any) => void;
type BinaryHandler = (buf: ArrayBuffer) => void;

export class Net {
  private ws: WebSocket | null = null;
  private rid = 0;
  private pending = new Map<number, { resolve: (v: any) => void; reject: (e: Error) => void }>();
  onMessage: Handler = () => {};
  onBinary: BinaryHandler = () => {};
  onConnection: (connected: boolean) => void = () => {};

  connect() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.binaryType = "arraybuffer";
    ws.onopen = () => this.onConnection(true);
    ws.onclose = () => {
      this.onConnection(false);
      for (const p of this.pending.values()) p.reject(new Error("disconnected"));
      this.pending.clear();
      setTimeout(() => this.connect(), 1000);
    };
    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string") return this.onBinary(ev.data as ArrayBuffer);
      let msg: any;
      try {
        msg = JSON.parse(ev.data);
      } catch (e) {
        console.error("Unparsable message from server", e, String(ev.data).slice(0, 200));
        return;
      }
      if (msg.type === "reply") {
        const p = this.pending.get(msg.rid);
        if (!p) return;
        this.pending.delete(msg.rid);
        msg.ok ? p.resolve(msg.result) : p.reject(new Error(msg.error));
        return;
      }
      this.onMessage(msg);
    };
    this.ws = ws;
  }

  request<T = any>(op: string, args: Record<string, unknown> = {}): Promise<T> {
    const rid = ++this.rid;
    return new Promise<T>((resolve, reject) => {
      if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return reject(new Error("not connected"));
      this.pending.set(rid, { resolve, reject });
      this.ws.send(JSON.stringify({ op, rid, ...args }));
    });
  }

  command(name: string, args: Record<string, unknown>) {
    return this.request("command", { name, args });
  }
}

export const net = new Net();

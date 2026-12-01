import type {
  SocketHandler,
  SocketMessage,
  SocketStatus,
  TokenGetter,
} from "./types";

export interface SocketClientOptions {
  /** Defaults to same-origin /ws (nginx forwards it to FastAPI). */
  url?: string;
  /** Get a current access JWT. Never put this token in the URL. */
  getToken: TokenGetter;
  /** Optional: obtain a NEW access JWT after the server closes with 4401. */
  refreshToken?: TokenGetter;
  /** For tests; normally the browser's WebSocket constructor. */
  socketFactory?: (url: string) => WebSocket;
  minReconnectMs?: number;
  maxReconnectMs?: number;
}

/** WebSocket transport, independent of React, so it can be tested in isolation. */
export class SocketClient {
  private readonly url: string;
  private getToken: TokenGetter;
  private refreshToken?: TokenGetter;
  private readonly makeSocket: (url: string) => WebSocket;
  private readonly minReconnectMs: number;
  private readonly maxReconnectMs: number;

  private socket: WebSocket | null = null;
  private active = false;
  private attempts = 0;
  private refreshedSinceSuccess = false;
  private refreshedToken: string | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private state: SocketStatus = "idle";
  private readonly statusSubscribers = new Set<() => void>();
  private readonly eventSubscribers = new Map<
    string,
    Set<(event: SocketMessage) => void>
  >();

  constructor(options: SocketClientOptions) {
    this.url = options.url ?? defaultWebSocketUrl();
    this.getToken = options.getToken;
    this.refreshToken = options.refreshToken;
    this.makeSocket = options.socketFactory ?? ((url) => new WebSocket(url));
    this.minReconnectMs = Math.max(1, options.minReconnectMs ?? 1_000);
    this.maxReconnectMs = Math.max(
      this.minReconnectMs,
      options.maxReconnectMs ?? 30_000,
    );
  }

  /** Update auth callbacks without creating a new socket on React re-renders. */
  setCredentials = (getToken: TokenGetter, refreshToken?: TokenGetter): void => {
    this.getToken = getToken;
    this.refreshToken = refreshToken;
  };

  /** Stable methods for React's useSyncExternalStore. */
  getStatus = (): SocketStatus => this.state;
  subscribeStatus = (listener: () => void): (() => void) => {
    this.statusSubscribers.add(listener);
    return () => this.statusSubscribers.delete(listener);
  };

  connect = (): void => {
    if (this.active) return;
    this.active = true;
    this.startSocket(false);
  };

  /** Explicitly restart after login or when credentials have changed. */
  reconnect = (): void => {
    this.active = false;
    this.clearReconnectTimer();
    const previous = this.socket;
    this.socket = null;
    previous?.close(1000, "Reconnecting");
    this.attempts = 0;
    this.refreshedSinceSuccess = false;
    this.refreshedToken = null;
    this.active = true;
    this.startSocket(false);
  };

  /** Intentional disconnect never schedules a retry. */
  disconnect = (): void => {
    this.active = false;
    this.clearReconnectTimer();
    const previous = this.socket;
    this.socket = null;
    if (previous && previous.readyState !== WebSocket.CLOSED) {
      previous.close(1000, "Client disconnected");
    }
    this.updateStatus("disconnected");
  };

  /** Returns false if authentication has not completed or socket is closed. */
  send = <T extends object>(type: string, data: T, id?: string): boolean => {
    if (type === "auth") return false;
    if (this.state !== "connected") return false;
    return this.sendRaw(this.socket, { type, data, ...(id ? { id } : {}) });
  };

  /** Feature callers can supply their own payload type, e.g. subscribe<ChatData>(). */
  subscribe = <T extends object>(
    type: string,
    handler: SocketHandler<T>,
  ): (() => void) => {
    const wrapper = (event: SocketMessage): void => {
      handler(event.data as T, event as SocketMessage<T>);
    };
    let listeners = this.eventSubscribers.get(type);
    if (!listeners) {
      listeners = new Set();
      this.eventSubscribers.set(type, listeners);
    }
    listeners.add(wrapper);
    return () => {
      listeners.delete(wrapper);
      if (listeners.size === 0) this.eventSubscribers.delete(type);
    };
  };

  private updateStatus(next: SocketStatus): void {
    if (this.state === next) return;
    this.state = next;
    for (const listener of this.statusSubscribers) listener();
  }

  private startSocket(isRetry: boolean): void {
    if (!this.active) return;
    this.updateStatus(isRetry ? "reconnecting" : "connecting");
    let socket: WebSocket;
    try {
      socket = this.makeSocket(this.url);
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.socket = socket;

    socket.addEventListener("open", () => {
      if (!this.active || this.socket !== socket) return;
      this.updateStatus("authenticating");
      void this.authenticate(socket);
    });
    socket.addEventListener("message", (event: MessageEvent) => {
      if (!this.active || this.socket !== socket) return;
      this.handleMessage(socket, event.data);
    });
    socket.addEventListener("close", (event: CloseEvent) => {
      if (this.socket !== socket) return; // Ignore stale sockets.
      this.socket = null;
      if (!this.active) return;
      if (event.code === 4401) {
        void this.handleAuthFailure();
      } else if (event.code === 1000) {
        this.active = false;
        this.updateStatus("disconnected");
      } else {
        // Includes heartbeat timeout 4408 and network error 1006.
        this.scheduleReconnect();
      }
    });
    // The close event handles retries. No duplicate retry on 'error'.
  }

  private async authenticate(socket: WebSocket): Promise<void> {
    try {
      const token = this.refreshedToken ?? (await this.getToken());
      if (!this.active || this.socket !== socket) return;
      if (!token) {
        this.stopForAuthentication(socket);
        return;
      }
      this.sendRaw(socket, { type: "auth", data: { token } });
    } catch {
      if (this.active && this.socket === socket) this.stopForAuthentication(socket);
    }
  }

  private stopForAuthentication(socket: WebSocket): void {
    this.active = false;
    this.socket = null;
    socket.close(1000, "Access token required");
    this.updateStatus("auth-required");
  }

  private handleMessage(socket: WebSocket, raw: unknown): void {
    if (typeof raw !== "string") return;
    let parsed: unknown;
    try {
      parsed = JSON.parse(raw) as unknown;
    } catch {
      return;
    }
    if (!isObject(parsed) || typeof parsed.type !== "string") return;
    const data = parsed.data === undefined ? {} : parsed.data;
    if (!isObject(data)) return;
    if (parsed.id !== undefined && typeof parsed.id !== "string") return;
    const message: SocketMessage = {
      type: parsed.type,
      data,
      ...(typeof parsed.id === "string" ? { id: parsed.id } : {}),
    };

    if (message.type === "ping") {
      this.sendRaw(socket, {
        type: "pong",
        data: {},
        ...(message.id ? { id: message.id } : {}),
      });
    }
    if (message.type === "auth.ok") {
      if (typeof message.data.user_id !== "number") return;
      this.attempts = 0;
      this.refreshedSinceSuccess = false;
      this.refreshedToken = null;
      this.updateStatus("connected");
    }
    // Ignore application events before the server confirms authentication.
    if (this.state !== "connected") return;
    for (const callback of this.eventSubscribers.get(message.type) ?? []) {
      callback(message);
    }
  }

  private async handleAuthFailure(): Promise<void> {
    if (!this.refreshToken || this.refreshedSinceSuccess) {
      this.active = false;
      this.updateStatus("auth-required");
      return;
    }
    this.refreshedSinceSuccess = true;
    try {
      const token = await this.refreshToken();
      if (!this.active) return;
      if (!token) {
        this.active = false;
        this.updateStatus("auth-required");
        return;
      }
      this.refreshedToken = token;
      this.scheduleReconnect();
    } catch {
      if (!this.active) return;
      this.active = false;
      this.updateStatus("auth-required");
    }
  }

  private sendRaw(socket: WebSocket | null, message: SocketMessage<object>): boolean {
    if (!socket || socket.readyState !== WebSocket.OPEN) return false;
    try {
      socket.send(JSON.stringify(message));
      return true;
    } catch {
      return false;
    }
  }

  private scheduleReconnect(): void {
    if (!this.active || this.reconnectTimer !== null) return;
    this.updateStatus("reconnecting");
    const delay = Math.min(
      this.maxReconnectMs,
      this.minReconnectMs * 2 ** Math.min(this.attempts, 30),
    );
    this.attempts += 1;
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.startSocket(true);
    }, delay);
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) clearTimeout(this.reconnectTimer);
    this.reconnectTimer = null;
  }
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function defaultWebSocketUrl(): string {
  if (typeof window === "undefined") return "ws://localhost:8000/ws";
  const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${window.location.host}/ws`;
}

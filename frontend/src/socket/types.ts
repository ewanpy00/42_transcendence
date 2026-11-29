/** The shared { type, data, id? } event envelope from docs/WS_PROTOCOL.md. */
export interface SocketMessage<T extends object = Record<string, unknown>> {
  type: string;
  data: T;
  id?: string;
}

export type SocketStatus =
  | "idle"
  | "connecting"
  | "authenticating"
  | "connected"
  | "reconnecting"
  | "auth-required"
  | "disconnected";

/** Call subscribe<MyPayload>("event.name", handler) for typed feature events. */
export type SocketHandler<T extends object> = (
  data: T,
  message: SocketMessage<T>,
) => void;

export type TokenGetter = () => string | null | Promise<string | null>;

export type SocketContextValue = {
  status: SocketStatus;
  isConnected: boolean;
  send: <T extends object>(type: string, data: T, id?: string) => boolean;
  subscribe: <T extends object>(
    type: string,
    handler: SocketHandler<T>,
  ) => () => void;
  reconnect: () => void;
  disconnect: () => void;
};

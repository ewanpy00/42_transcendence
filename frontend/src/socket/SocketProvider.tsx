import { useEffect, useMemo, useSyncExternalStore } from "react";
import type { ReactNode } from "react";
import { SocketClient } from "./socketClient";
import { SocketContext } from "./socketContext";
import type { SocketContextValue, TokenGetter } from "./types";

type SocketProviderProps = {
  children: ReactNode;
  /** FE1 auth owns the token. Don't store or hardcode secrets in the UI kit. */
  getToken: TokenGetter;
  /** Optional FE1 auth refresh function; should return a new access token. */
  refreshToken?: TokenGetter;
  /** For local dev, pass ws://localhost:8000/ws or VITE_WS_URL. */
  url?: string;
  /** Start only after the user is signed in. */
  enabled?: boolean;
};

/** Share one WebSocket per mounted provider/browser tab. */
export function SocketProvider({
  children,
  getToken,
  refreshToken,
  url,
  enabled = true,
}: SocketProviderProps) {
  // Create one stable client per URL. Auth callbacks are synchronized in an
  // effect so inline getToken functions do not tear down the connection.
  const client = useMemo(
    () => new SocketClient({ url, getToken: () => null }),
    [url],
  );

  useEffect(() => {
    client.setCredentials(getToken, refreshToken);
  }, [client, getToken, refreshToken]);

  const status = useSyncExternalStore(
    client.subscribeStatus,
    client.getStatus,
    client.getStatus,
  );

  useEffect(() => {
    if (enabled) client.connect();
    else client.disconnect();
    return () => client.disconnect();
  }, [client, enabled]);

  const value: SocketContextValue = useMemo(
    () => ({
      status,
      isConnected: status === "connected",
      send: client.send,
      subscribe: client.subscribe,
      reconnect: client.reconnect,
      disconnect: client.disconnect,
    }),
    [client, status],
  );

  return (
    <SocketContext.Provider value={value}>{children}</SocketContext.Provider>
  );
}

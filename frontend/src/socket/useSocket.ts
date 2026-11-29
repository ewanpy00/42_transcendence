import { useContext } from "react";
import { SocketContext } from "./socketContext";
import type { SocketContextValue } from "./types";

/** Call inside a SocketProvider to read status/send/subscribe/reconnect. */
export function useSocket(): SocketContextValue {
  const value = useContext(SocketContext);
  if (!value) throw new Error("useSocket must be used inside SocketProvider");
  return value;
}

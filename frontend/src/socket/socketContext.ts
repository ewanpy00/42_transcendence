import { createContext } from "react";
import type { SocketContextValue } from "./types";

export const SocketContext = createContext<SocketContextValue | null>(null);

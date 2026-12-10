import type { SocketContextValue } from "../../socket";
import type {
  MatchmakingPreferences,
  MatchmakingProtocol,
  QueueState,
} from "./matchmakingProtocol";

type Transport = Pick<
  SocketContextValue,
  "send" | "subscribe"
>;

type Callbacks = {
  onQueueStatus: (status: QueueState) => void;
  onMatch: (data: Record<string, unknown>) => void;
};

/**
 * Connects matchmaking actions to FE2-02.
 * Requires the confirmed BE-06 protocol.
 */
export function createMatchmakingSocket(
  socket: Transport,
  protocol: MatchmakingProtocol
) {
  return {
    join(preferences: MatchmakingPreferences): boolean {
      return socket.send(
        protocol.events.join,
        protocol.encodeJoin(preferences)
      );
    },

    cancel(): boolean {
      return socket.send(
        protocol.events.cancel,
        protocol.encodeCancel()
      );
    },

    listen(callbacks: Callbacks): () => void {
      const stopStatus = socket.subscribe<
        Record<string, unknown>
      >(protocol.events.queueStatus, (data) => {
        const status = protocol.parseQueueStatus(data);
        if (status !== null) {
          callbacks.onQueueStatus(status);
        }
      });

      const stopMatch = socket.subscribe<
        Record<string, unknown>
      >(protocol.events.matched, (data) => {
        const match = protocol.parseMatch(data);
        if (match !== null) {
          callbacks.onMatch(match);
        }
      });

      return () => {
        stopStatus();
        stopMatch();
      };
    },
  };
}

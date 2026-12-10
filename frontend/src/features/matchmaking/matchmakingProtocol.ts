/**
 * FE2-03 contract boundary.
 * BE-06 must confirm event names and payload formats.
 */

export type MatchmakingPreferences = {
  role: string;
  minAge: number;
  maxAge: number;
  gender: string;
};

export type QueueState = "idle" | "queued";

export type MatchmakingProtocol = {
  events: {
    join: string;
    cancel: string;
    queueStatus: string;
    matched: string;
  };

  encodeJoin: (
    preferences: MatchmakingPreferences
  ) => Record<string, unknown>;

  encodeCancel: () => Record<string, unknown>;

  parseQueueStatus: (
    data: Record<string, unknown>
  ) => QueueState | null;

  parseMatch: (
    data: Record<string, unknown>
  ) => Record<string, unknown> | null;
};

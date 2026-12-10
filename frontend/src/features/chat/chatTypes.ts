export type ChatSessionState =
  | 'waiting'
  | 'connected'
  | 'disconnected'

export type ChatMessage = {
  id: string
  text: string
  sender: 'self' | 'partner'
  sentAt?: string
}

export type ChatSession = {
  state: ChatSessionState
  partnerName?: string
  messages: ChatMessage[]
}

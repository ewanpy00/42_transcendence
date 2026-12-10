import './ChatPage.css'

import { Avatar } from '../../components/ui/Avatar'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { useSocket } from '../../socket/useSocket'
import type { ChatSession } from './chatTypes'

type ChatPageProps = {
  session?: ChatSession
}

const emptySession: ChatSession = {
  state: 'waiting',
  messages: [],
}

export default function ChatPage({
  session = emptySession,
}: ChatPageProps) {
  const { status, isConnected } = useSocket()

  const isActive = session.state === 'connected'
  const isDisconnected = session.state === 'disconnected'

  const sessionTitle = isActive
    ? 'Chat session connected'
    : isDisconnected
      ? 'Chat session disconnected'
      : 'Waiting for a chat session'

  const sessionDescription = isActive
    ? 'You are connected to a chat partner.'
    : isDisconnected
      ? 'Your chat session was interrupted or ended.'
      : 'Waiting for matchmaking to assign a partner.'

  return (
    <section className="chat-page" aria-labelledby="chat-title">
      <header className="chat-page__header">
        <div>
          <h1 id="chat-title">Chat</h1>
          <p>Meet and communicate with your partner.</p>
        </div>

        <div className="chat-page__connection" role="status">
          WebSocket: {status}
          {isConnected ? ' (online)' : ''}
        </div>
      </header>

      <div
        className={`chat-page__session chat-page__session--${session.state}`}
        role="status"
      >
        <h2>{sessionTitle}</h2>
        <p>{sessionDescription}</p>
      </div>

      <div className="chat-page__partner">
        <Avatar name={isActive ? session.partnerName || 'Partner' : 'Partner'} />

        <div className="chat-page__partner-details">
          <strong>
            {isActive ? session.partnerName || 'Partner' : 'No active partner'}
          </strong>
          <span>
            {isActive ? 'In a chat session' : 'Not connected to a partner'}
          </span>
        </div>

        <div className="chat-page__actions">
          <Button variant="secondary" disabled>
            Skip
          </Button>

          <Button variant="danger" disabled>
            Leave
          </Button>
        </div>
      </div>

      <div
        className="chat-page__messages"
        role="log"
        aria-label="Chat messages"
        aria-live="polite"
      >
        {session.messages.length === 0 ? (
          <p className="chat-page__empty">
            {isActive
              ? 'No messages yet.'
              : 'Your messages will appear here when a chat starts.'}
          </p>
        ) : (
          session.messages.map((message) => (
            <div
              key={message.id}
              className={`chat-page__message chat-page__message--${message.sender}`}
            >
              <span>{message.text}</span>
            </div>
          ))
        )}
      </div>

      <div className="chat-page__composer">
        <Input
          id="chat-message"
          label="Message"
          placeholder={
            isActive
              ? 'Messaging will be enabled after backend integration'
              : 'Waiting for a chat session...'
          }
          disabled
        />

        <Button disabled>
          Send
        </Button>
      </div>
    </section>
  )
}

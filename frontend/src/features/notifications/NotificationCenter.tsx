import { useRef, useState } from 'react'
import { Button } from '../../components/ui/Button'
import { Toast } from '../../components/ui/Toast'
import './NotificationCenter.css'

type Notification = {
  id: number
  title: string
  message: string
  read: boolean
}

const DEMO_NOTIFICATIONS: Notification[] = [
  {
    id: 1,
    title: 'New friend request',
    message: 'Demo_Maya sent you a friend request.',
    read: false,
  },
  {
    id: 2,
    title: 'New message',
    message: 'Demo_Alex sent you a message.',
    read: false,
  },
  {
    id: 3,
    title: 'Welcome!',
    message: 'Welcome to Transcendence.',
    read: true,
  },
]

export function NotificationCenter() {
  const [open, setOpen] = useState(false)
  const [notifications, setNotifications] =
    useState<Notification[]>(DEMO_NOTIFICATIONS)
  const [toast, setToast] = useState<string | null>(null)
  const nextId = useRef(100)

  const unreadCount = notifications.filter(item => !item.read).length

  function toggleRead(id: number) {
    setNotifications(previous =>
      previous.map(item =>
        item.id === id ? { ...item, read: !item.read } : item
      )
    )
  }

  function markAllRead() {
    setNotifications(previous =>
      previous.map(item => ({ ...item, read: true }))
    )
  }

  function deleteNotification(id: number) {
    setNotifications(previous =>
      previous.filter(item => item.id !== id)
    )
  }

  function simulateIncomingNotification() {
    nextId.current += 1

    const newNotification: Notification = {
      id: nextId.current,
      title: 'New notification',
      message: 'A preview notification just arrived!',
      read: false,
    }

    setNotifications(previous => [newNotification, ...previous])
    setToast(newNotification.message)
  }

  return (
    <div className="notifications-center">
      <button
        type="button"
        className="notifications-bell"
        aria-label={`Notifications, ${unreadCount} unread`}
        aria-expanded={open}
        aria-controls="notifications-panel"
        onClick={() => setOpen(previous => !previous)}
      >
        <span aria-hidden="true">🔔</span>
        {unreadCount > 0 && (
          <span className="notifications-count">{unreadCount}</span>
        )}
      </button>

      {open && (
        <section
          id="notifications-panel"
          className="notifications-panel"
          aria-label="Notifications"
        >
          <header className="notifications-header">
            <h2>Notifications</h2>
            <button type="button" onClick={() => setOpen(false)}>
              Close
            </button>
          </header>

          <p className="notifications-preview">
            Preview mode — sample notifications only.
          </p>

          <div className="notifications-toolbar">
            <Button
              variant="secondary"
              onClick={simulateIncomingNotification}
            >
              Simulate incoming
            </Button>

            <Button
              variant="secondary"
              disabled={unreadCount === 0}
              onClick={markAllRead}
            >
              Mark all read
            </Button>
          </div>

          {notifications.length === 0 ? (
            <p className="notifications-empty">
              You're all caught up!
            </p>
          ) : (
            <ul className="notifications-list">
              {notifications.map(item => (
                <li
                  key={item.id}
                  className={`notification-item ${
                    item.read ? '' : 'notification-item--unread'
                  }`}
                >
                  <div className="notification-content">
                    <strong>{item.title}</strong>
                    <p>{item.message}</p>
                    <span>{item.read ? 'Read' : 'Unread'}</span>
                  </div>

                  <div className="notification-actions">
                    <Button
                      variant="secondary"
                      onClick={() => toggleRead(item.id)}
                    >
                      {item.read ? 'Mark unread' : 'Mark read'}
                    </Button>

                    <Button
                      variant="danger"
                      onClick={() => deleteNotification(item.id)}
                    >
                      Delete
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {toast && (
        <div className="notifications-toast">
          <Toast
            message={toast}
            variant="info"
            onClose={() => setToast(null)}
          />
        </div>
      )}
    </div>
  )
}

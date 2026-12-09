
import { useState } from 'react'
import type { ReactNode } from 'react'
import { Avatar } from '../components/ui/Avatar'
import { Button } from '../components/ui/Button'
import { Input } from '../components/ui/Input'
import './FriendsPage.css'

type FriendTab = 'friends' | 'requests' | 'discover'

type PreviewUser = {
  id: number
  username: string
  role: 'teacher' | 'student'
  language: string
  age: number
  bio: string
}

// Sample accounts for UI testing ONLY.
// Replace with DB-04 API responses when available.
const PREVIEW_USERS: PreviewUser[] = [
  {
    id: 101,
    username: 'Demo_Alex',
    role: 'teacher',
    language: 'English',
    age: 24,
    bio: 'I enjoy helping people practice English.',
  },
  {
    id: 102,
    username: 'Demo_Maya',
    role: 'student',
    language: 'Spanish',
    age: 22,
    bio: 'Looking for language exchange partners.',
  },
  {
    id: 103,
    username: 'Demo_Yuki',
    role: 'teacher',
    language: 'Japanese',
    age: 25,
    bio: 'Happy to practice Japanese with new friends.',
  },
  {
    id: 104,
    username: 'Demo_Noor',
    role: 'student',
    language: 'Arabic',
    age: 21,
    bio: 'I love meeting people from around the world.',
  },
]

function FriendCard({
  person,
  onView,
  children,
}: {
  person: PreviewUser
  onView: () => void
  children: ReactNode
}) {
  return (
    <article className="friend-card">
      <Avatar name={person.username} />

      <div className="friend-card-info">
        <h3>{person.username}</h3>
        <p>
          {person.language} · {person.role}
        </p>
        <button
          className="friend-profile-link"
          type="button"
          onClick={onView}
        >
          View profile
        </button>
      </div>

      <div className="friend-actions">
        {children}
      </div>
    </article>
  )
}

function FriendsPage() {
  const [tab, setTab] = useState<FriendTab>('friends')
  const [search, setSearch] = useState('')

  const [friends, setFriends] = useState<number[]>([101])
  const [incoming, setIncoming] = useState<number[]>([102])
  const [outgoing, setOutgoing] = useState<number[]>([103])

  const [selectedId, setSelectedId] = useState<number | null>(null)

  const selectedUser =
    PREVIEW_USERS.find(user => user.id === selectedId) ?? null

  const friendUsers = PREVIEW_USERS.filter(user =>
    friends.includes(user.id)
  )

  const incomingUsers = PREVIEW_USERS.filter(user =>
    incoming.includes(user.id)
  )

  const outgoingUsers = PREVIEW_USERS.filter(user =>
    outgoing.includes(user.id)
  )

  const discoverUsers = PREVIEW_USERS.filter(user =>
    user.username.toLowerCase().includes(search.toLowerCase())
  )

  function sendRequest(id: number) {
    if (
      friends.includes(id) ||
      incoming.includes(id) ||
      outgoing.includes(id)
    ) {
      return
    }

    setOutgoing(previous => [...previous, id])
  }

  function acceptRequest(id: number) {
    setIncoming(previous => previous.filter(value => value !== id))
    setFriends(previous =>
      previous.includes(id) ? previous : [...previous, id]
    )
  }

  function declineRequest(id: number) {
    setIncoming(previous => previous.filter(value => value !== id))
  }

  function cancelRequest(id: number) {
    setOutgoing(previous => previous.filter(value => value !== id))
  }

  function removeFriend(id: number) {
    setFriends(previous => previous.filter(value => value !== id))
  }

  return (
    <section className="friends-page">
      <header className="friends-header">
        <div>
          <h1>My Friends</h1>
          <p>Meet and connect with language partners.</p>
        </div>
      </header>

      <div className="friends-preview-notice" role="status">
        Preview mode: These are sample accounts. Actions are local
        only and reset when you refresh the page.
      </div>

      <div className="friends-tabs" role="group" aria-label="Friend sections">
        <button
          type="button"
          className={tab === 'friends' ? 'active' : ''}
          aria-pressed={tab === 'friends'}
          onClick={() => setTab('friends')}
        >
          Friends ({friends.length})
        </button>

        <button
          type="button"
          className={tab === 'requests' ? 'active' : ''}
          aria-pressed={tab === 'requests'}
          onClick={() => setTab('requests')}
        >
          Requests ({incoming.length})
        </button>

        <button
          type="button"
          className={tab === 'discover' ? 'active' : ''}
          aria-pressed={tab === 'discover'}
          onClick={() => setTab('discover')}
        >
          Add friends
        </button>
      </div>

      {tab === 'friends' && (
        <div className="friends-list">
          <h2>Your friends</h2>

          {friendUsers.length === 0 && (
            <p className="friends-empty">
              No friends yet. Explore the Add friends section!
            </p>
          )}

          {friendUsers.map(person => (
            <FriendCard
              key={person.id}
              person={person}
              onView={() => setSelectedId(person.id)}
            >
              <Button
                variant="danger"
                onClick={() => removeFriend(person.id)}
              >
                Remove
              </Button>
            </FriendCard>
          ))}
        </div>
      )}

      {tab === 'requests' && (
        <div className="friends-list">
          <h2>Received requests</h2>

          {incomingUsers.length === 0 && (
            <p className="friends-empty">No incoming requests.</p>
          )}

          {incomingUsers.map(person => (
            <FriendCard
              key={person.id}
              person={person}
              onView={() => setSelectedId(person.id)}
            >
              <Button onClick={() => acceptRequest(person.id)}>
                Accept
              </Button>
              <Button
                variant="secondary"
                onClick={() => declineRequest(person.id)}
              >
                Decline
              </Button>
            </FriendCard>
          ))}

          <h2>Sent requests</h2>

          {outgoingUsers.length === 0 && (
            <p className="friends-empty">No outgoing requests.</p>
          )}

          {outgoingUsers.map(person => (
            <FriendCard
              key={person.id}
              person={person}
              onView={() => setSelectedId(person.id)}
            >
              <Button
                variant="secondary"
                onClick={() => cancelRequest(person.id)}
              >
                Cancel request
              </Button>
            </FriendCard>
          ))}
        </div>
      )}

      {tab === 'discover' && (
        <div className="friends-list">
          <h2>Find people</h2>

          <Input
            id="friend-search"
            label="Search by username"
            placeholder="Search sample users..."
            value={search}
            onChange={event => setSearch(event.target.value)}
          />

          {discoverUsers.length === 0 && (
            <p className="friends-empty">No matching users found.</p>
          )}

          {discoverUsers.map(person => {
            const isFriend = friends.includes(person.id)
            const isIncoming = incoming.includes(person.id)
            const isOutgoing = outgoing.includes(person.id)

            return (
              <FriendCard
                key={person.id}
                person={person}
                onView={() => setSelectedId(person.id)}
              >
                {isFriend ? (
                  <span className="friend-status">Already friends</span>
                ) : isIncoming ? (
                  <Button onClick={() => acceptRequest(person.id)}>
                    Accept request
                  </Button>
                ) : isOutgoing ? (
                  <span className="friend-status">Request sent</span>
                ) : (
                  <Button onClick={() => sendRequest(person.id)}>
                    Add friend
                  </Button>
                )}
              </FriendCard>
            )
          })}
        </div>
      )}

      {selectedUser && (
        <aside className="friend-detail" aria-label="Friend profile">
          <div className="friend-detail-header">
            <h2>Profile details</h2>
            <Button
              variant="secondary"
              onClick={() => setSelectedId(null)}
            >
              Close
            </Button>
          </div>

          <Avatar name={selectedUser.username} />

          <h3>{selectedUser.username}</h3>
          <p>Role: {selectedUser.role}</p>
          <p>Age: {selectedUser.age}</p>
          <p>Language: {selectedUser.language}</p>
          <p>{selectedUser.bio}</p>
        </aside>
      )}
    </section>
  )
}

export default FriendsPage

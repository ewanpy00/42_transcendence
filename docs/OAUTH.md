# OAuth 2.0 login (BE-03)

Users can sign in with **Google**, **GitHub** and **42** besides email and password. The backend runs the authorization code flow; the browser only ever sees a one-time ticket, never a token in a URL.

## Flow

```
browser                         backend                              provider
  | GET /api/v1/auth/oauth/google/login  |                                  |
  |------------------------------------->| state -> Redis (10 min)          |
  |<-- 302 to provider + oauth_state cookie                                 |
  |------------------------------------------------------------------------>| user consents
  |<-- 302 /api/v1/auth/oauth/google/callback?code&state -------------------|
  |------------------------------------->| check state == cookie, code -> token,
  |                                      | read profile, find/link/create user
  |<-- 302 <FRONTEND_URL>/oauth/callback?ticket=... (one-time, 60 s)        |
  | POST /api/v1/auth/oauth/exchange {ticket}                               |
  |------------------------------------->|                                  |
  |<-- {access_token, refresh_token, ...} (same as /auth/login)             |
```

## Endpoints

| Method | Path | Notes |
|---|---|---|
| GET | `/api/v1/auth/oauth/providers` | Configured providers: `[{name, label, login_url}]`. Show one button per entry. |
| GET | `/api/v1/auth/oauth/{provider}/login` | `provider` is `google`, `github` or `42`. **Navigate** the browser here (`window.location`), do not `fetch` it. 404 if the provider is not configured. |
| GET | `/api/v1/auth/oauth/{provider}/callback` | Called by the provider, not by the frontend. |
| POST | `/api/v1/auth/oauth/exchange` | Body `{"ticket": "..."}`. Returns the same token pair as `/auth/login`. 401 if the ticket is unknown, expired (60 s) or already used. |

## Frontend callback page (FE1-03)

The backend always ends on `<FRONTEND_URL>/oauth/callback` (path: `OAUTH_FRONTEND_CALLBACK_PATH`):

- `?ticket=<ticket>`: call `POST /api/v1/auth/oauth/exchange`, then `GET /api/v1/auth/me`, store the session as after a password login. Remove the ticket from the address bar (`history.replaceState`).
- `?error=<code>&provider=<name>`: show a message and a link back to the login page.

| `error` | Meaning | Suggested message |
|---|---|---|
| `access_denied` | The user cancelled on the provider's page. | "Login cancelled." |
| `email_unverified` | The provider gave no verified email (e.g. GitHub account without one). | "Your {provider} account has no verified email." |
| `invalid_state` | The attempt expired (10 min), was opened in another browser, or the page was reloaded. | "Login expired, please try again." |
| `provider_error` | The provider could not be reached or refused the code. | "Could not log in with {provider}, try again later." |
| `invalid_request`, `unknown_provider` | Malformed callback. | "Login failed." |

## Accounts

- An OAuth account is matched by the provider's user id first, so changing the email at the provider keeps the same local user.
- Otherwise it is **linked by email** to an existing account (case-insensitive), or a new user is created. Only a **verified** email is accepted: Google `email_verified`, GitHub's verified emails from `/user/emails`, 42's school address.
- New users get a username from the provider login / first name, made unique with `_2`, `_3`, ... They have no password (`hashed_password` empty) and sign in only through a provider.
- New users still need to fill in their profile (BE-04) before matchmaking.

Storage: links live in an in-memory `OAuthIdentityRepository` until DB-02. Suggested table for the DB owner:

| Column | Type | Constraints |
|---|---|---|
| id | integer | PK |
| user_id | integer | FK -> users.id, NN, ON DELETE CASCADE |
| provider | text | NN (`google`, `github`, `42`) |
| subject | text | NN, the provider's user id |
| created_at | timestamp | NN, DEFAULT now |

- `UNIQUE (provider, subject)`; `users.hashed_password` becomes nullable.

## Setup

Register an OAuth app at each provider. The **redirect / callback URL** is

```
<FRONTEND_URL>/api/v1/auth/oauth/<google|github|42>/callback
```

e.g. `https://localhost/api/v1/auth/oauth/github/callback`. It must match exactly, scheme and port included. Set `OAUTH_REDIRECT_BASE_URL` if the API is reached on another origin than `FRONTEND_URL`.

| Provider | Where | Scopes | `.env` |
|---|---|---|---|
| Google | Google Cloud Console → APIs & Services → Credentials → OAuth client ID (Web application) | `openid email profile` | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` |
| GitHub | Settings → Developer settings → OAuth Apps | `read:user user:email` | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` |
| 42 | intra.42.fr → Settings → API → Register a new app | `public` | `FORTYTWO_CLIENT_ID`, `FORTYTWO_CLIENT_SECRET` |

A provider without both values is hidden from `/providers`. Secrets go in `.env` only.

## Security notes

- `state` is random, single-use, bound to the provider, expires after 10 minutes and must equal the `HttpOnly`, `SameSite=Lax` `oauth_state` cookie: a callback URL from another browser is rejected (login CSRF).
- Google also uses PKCE (S256).
- The provider's access token is used once to read the profile and is not stored.
- Known limit: password sign-up does not verify emails yet, so someone could register with another person's address before that person signs in with a provider. The account would then be linked, and the person who registered would keep the password. Email verification at sign-up closes this.

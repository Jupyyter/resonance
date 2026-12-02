# Sign in with GitHub

A second button next to Google's, on the login and sign-up pages. It works the same way (`docs/google.md`), and the steps both share are in `instruments/conturi_externe.py`.

## 1. Set it up at GitHub (once)

1. On GitHub: your profile picture → **Settings** → **Developer settings** (at the bottom of the left menu) → **OAuth Apps** → **New OAuth App**.
2. Fill in:
   - Application name: `Resonance` (people see it on GitHub's "Authorize" page)
   - Homepage URL: `http://localhost:8000`
   - Application description: optional
   - **Redirect URIs**: `http://localhost:8000/login/github/inapoi`, then **Add redirect URI** and `http://127.0.0.1:8000/login/github/inapoi`, so the site works at both addresses
   - Leave **Allow wildcard matching** and **Enable Device Flow** unticked. **Expire user access tokens** can stay ticked: the site uses the token once, right away, and never keeps it.
3. **Register application**. The next page shows the **Client ID**.
4. Click **Generate a new client secret** and copy it right away: GitHub shows it only once. If you lose it, generate another one and delete the old one.

## 2. Put the keys in `.env`

```
GITHUB_CLIENT_ID=Ov23li...
GITHUB_CLIENT_SECRET=...
```

Restart `runserver`. While either value is empty, the GitHub button doesn't show. The secret stays in `.env`, which git ignores; never commit it.

## 3. The button and the GitHub logo

GitHub doesn't publish a "Sign in with GitHub" button, only its logo and the rules for using it (github.com/logos: it may be used to show that a site works with GitHub). So the button is the usual one: GitHub's near-black (#24292f), the mark in white, "Sign in with GitHub", the same size, corners and font as Google's above it. The mark is a circle 23 units wide in its 24-unit file, so it's drawn 24/23 larger: its circle is then exactly as wide as Google's "G" (1.5rem).

The mark is already in the project, as `instruments/static/imagini/github-mark.svg`: GitHub's own file, unchanged, from GitHub's icon set (the npm package `@primer/octicons`, MIT licence, `build/svg/mark-github-24.svg`). It's black; the button shows it white (`filter: invert(1)`), as GitHub does on dark backgrounds.

## 4. How it works

`instruments/views_github.py`, two views, the same as Google's:

1. **`github_start`** (`POST /login/github`): saves a random `state` and a PKCE secret in the session, then sends the browser to GitHub. The site asks only for the `user:email` scope: it can read the person's email addresses, nothing else.
2. **`github_inapoi`** (`GET /login/github/inapoi`): checks the `state`, then trades the one-time code for an access token, server to server, with the client secret and the PKCE secret.

Here GitHub differs from Google: it has no signed ID token. With the access token, the site asks GitHub's API two things, then forgets the token:

- `GET https://api.github.com/user`: GitHub's id for the person (a number that never changes), their login and their name;
- `GET https://api.github.com/user/emails`: their addresses, and which ones GitHub has verified.

The email used is the person's main (primary) GitHub address if GitHub verified it, otherwise their first verified one. GitHub's forwarding addresses (`...@users.noreply.github.com`) are never used. A GitHub account with no verified address can't log in.

Then the account is found, linked or created, as with Google:

| The person | What happens |
|---|---|
| Logged in with GitHub before | Found by `github_id` |
| Has an account with the same email (from the sign-up form, or made with Google) | The account gets linked: one account, whichever button they use |
| New | An account with no password; the username is their GitHub login (`Ana-Pop` → `ana-pop`) |

## 5. Tests

`instruments/tests_github.py` (13 tests) replaces the calls to GitHub with fake answers, so the tests run offline:

```
python manage.py test instruments
```

## 6. Online

On a real domain, change the callback URL in the OAuth app's settings to `https://your-domain/login/github/inapoi` (or make a second OAuth app for the live site, which keeps `localhost` working for development).

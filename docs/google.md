# Sign in with Google

One button on the login and sign-up pages. The person picks their Google account on Google's page and comes back logged in. Their Google password never reaches the site.

## 1. Set it up at Google (once)

1. Open the Google Cloud console and pick (or create) a project for the site.
2. Go to **Google Auth Platform**. The first time, it asks you to register the app: the app name (Resonance), a support email, and "External" as the audience. That's enough for testing; the site only asks for the person's name and email, which need no review.
3. Go to **Clients → Create client**:
   - Application type: **Web application**
   - Name: anything, for example `Resonance local`
   - **Authorized redirect URIs**, add both:
     ```
     http://localhost:8000/login/google/inapoi
     http://127.0.0.1:8000/login/google/inapoi
     ```
   - Leave "Authorized JavaScript origins" empty: the site never talks to Google from the browser.
4. Click **Create**. Copy the **Client ID** and the **Client secret** right away. The secret is shown only this once; if you lose it, add a new secret to the same client.

Changes to the redirect addresses can take from a few minutes to a few hours to work at Google. Until then, Google answers with `redirect_uri_mismatch`.

## 2. Put the keys in `.env`

```
GOOGLE_CLIENT_ID=1234567890-abc...apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-...
```

Restart `runserver`. While either value is empty, the button doesn't show, and the rest of the site works as before. The secret stays in `.env`, which git ignores; never commit it.

## 3. The button, and the Google "G"

The button is drawn the way Google's branding guidelines describe Google's own button (light theme): white, a 1px `#747775` outline, `#1F1F1F` text in Roboto Medium (in `static/fonturi/`), the "G" on the left and Google's grey veil on hover. Its size and corners are the site's, so it matches every other button: 3rem high (51px), the site's 12px corners, the text 1rem, the "G" 1.5rem. The capitals of its words are what's centred (`text-box: trim-both cap alphabetic`), so they sit level with the "G". It's a plain button of this site's form, so it works without JavaScript and sends "Keep me logged in for a day" along. On the login and sign-up pages the two buttons are the right-hand column, centred, one under the other, after "or".

(Google also offers a button its own script draws on the page, in a frame from accounts.google.com. It looks the same, but it loads Google's script on the login page, needs the site's addresses under "Authorized JavaScript origins", and signs in another way, so this site doesn't use it.)

The "G" is in the project: `instruments/static/imagini/google-g.svg`, Google's file as you downloaded it. It's Google's round **icon button** (the "G" in the middle of a white circle with a grey outline, 40 units square). The site shows it at twice the logo's square and lets only the middle show: the "G" unchanged, without the circle and its outline (`templatetags/conectare.py` tells the icon button from a "G" on its own by that 40-unit size, whatever the circle is drawn with). A "G" on its own works too, shown as it is.

To replace it:

(Google also offers a button its own script draws on the page, in a frame from accounts.google.com. It looks the same, but it loads Google's script on the login page, needs the site's addresses under "Authorized JavaScript origins", and signs in another way, so this site doesn't use it.)

1. On the **Sign in with Google Branding Guidelines** page, click **Download Pre-Approved Brand Icons**. You get a zip.
2. In it, take the colour "G", on its own or as the round icon button, as SVG.
3. Save it, unchanged, as:

```
instruments/static/imagini/google-g.svg
```

Reload the login page. Without the file the button shows without a "G", and while developing a note under the buttons says so.

## 4. How it works

`instruments/views_google.py`, two views (the steps they share with GitHub's are in `instruments/conturi_externe.py`):

1. **`google_start`** (`POST /login/google`). The button is a second submit button of the login form (`formaction`), so the "Keep me logged in for a day" box is sent along with it. The view saves in the session a random `state`, a PKCE secret, the box's value and the `next` address. Then it sends the browser to Google, with the SHA-256 hash of the PKCE secret.
2. **`google_inapoi`** (`GET /login/google/inapoi`). Google sends the browser back with a one-time code and the same `state`. The view:
   - refuses the answer if the `state` isn't the one in the session (someone else started it);
   - trades the code for an ID token, server to server, with the client secret and the PKCE secret;
   - checks the token's signature with Google's public keys (`google-auth`), and that it was issued for this site's client ID and hasn't expired;
   - refuses emails Google hasn't verified.

Then it finds the account:

| The person | What happens |
|---|---|
| Logged in with Google before | Found by `google_id`, Google's permanent id for them (it doesn't change when the email does) |
| Has an account from the sign-up form, same email | The account gets linked: they now log in either way |
| New | An account is created with their name and email, and no password. Nothing else is asked: checkout asks for a phone and an address when an order needs them |

The person is logged in exactly like with the login form: the same session data, the same one-day or browser-session rule.

An account made with Google has no password. The "Change password" page notices that and becomes "Set a password", without the "old password" field. After that, the person can also log in with their username.

## 5. Tests

`instruments/tests_google.py` (13 tests) replaces the call to Google with a fake answer, so the tests run offline:

```
python manage.py test instruments
```

## 6. Online

On a real domain, add its address to the client's redirect URIs (`https://your-domain/login/google/inapoi`; outside `localhost`, Google requires HTTPS), and the domain to `ALLOWED_HOSTS`.

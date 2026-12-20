# Lab 8: the 403 page, groups and permissions, the offer, blocked accounts

## 1. Apply it

Lab 8 comes in the same zip as lab 7, with the same migration: follow docs/lab7.md, section 1. Then:

```
python manage.py conturi_demo --parola o-parola-a-ta
```

It makes one account in each group, with that password (without `--parola`, a random one each, printed once):

| Account | Group | What it can do |
|---|---|---|
| `produse` | Administratori_produse | add, change and delete instruments: `/produse/adauga`, and in the admin |
| `site` | Administratori_site | every permission; the only ones who open `/info` and `/log` |
| `moderator` | Moderatori | in the admin: see the users, change their names and email, block and unblock them |
| `client` | none | an ordinary customer, to block and unblock |

Run it again whenever you want: it sets the passwords again and puts the accounts back in their groups. The lab also asks you to create a user in the admin yourself: Users → Add user (section 3).

Your own admin account (`createsuperuser`) has every permission, so it can add instruments and send promotions. `/info` and `/log` are for the group only, though, so add it to `Administratori_site` in the admin if you want it to see them.

### Commit

```
git add .
git commit -m "Laborator 8: pagina 403, grupuri si permisiuni, oferta, blocarea conturilor"
git push
```

## 2. Task 1: the 403 page

`templates/instruments/403.html`, returned by `interzis.raspuns_403(request, titlu, mesaj_personalizat)` as an `HttpResponseForbidden`. The texts below are the lab's, and the site's Romanian version has them word for word; in English, the page shows their translation (docs/limbi.md). So for the presentation, switch the site to Română, at the bottom of the page.

| Requirement | Where |
|---|---|
| Says that the resource can't be accessed | "Nu ai voie să accesezi resursa de la această adresă." |
| "Salut [username]" when logged in, "Salut preastimate anonim" when not, decided in the template | `{% if user.is_authenticated %}` in `403.html` |
| `titlu` in an `<h1>`, "Eroare 403" when it's empty | `{% if titlu %}{{ titlu }}{% else %}{% translate "Error 403" %}{% endif %}`, "Eroare 403" in Romanian |
| `mesaj_personalizat`, by the reason for the 403 | each view gives its own: adding instruments, the offer, `/info` and `/log`, promotions |
| `N_MAX_403` in settings, more than 1 | `settings.N_MAX_403 = 5` |
| How many 403 pages this session has reached, and a warning in red past N_MAX_403 | `request.session["accesari_403"]`, counted by `raspuns_403()`; past 5, the red note (`.avertisment-403`) |
| `/interzis`, straight to the page | `interzis.interzis` |

Any other `PermissionDenied` lands on the same page: `handler403 = "instruments.interzis.eroare_403"` in `resonance/urls.py` (a moderator opening a password page in the admin, for example).

## 3. Task 2: the admin, groups, and who sees what

| Requirement | Where |
|---|---|
| The custom user in the admin; after adding one (username and password), the next page has the extra fields | `UserAdmin` in `admin.py`: the add page asks for the username, the password and the contact details; the page that opens after saving has every field, the delivery details, the email's confirmation, the offers, the suspension and the block included |
| A group "Administratori_produse" with every permission on the products, and a user in it | made after `migrate` (`grupuri.py`): add, change, delete and view instruments. `conturi_demo` puts `produse` in it |
| The add-instrument form checks the permission; without it, `HttpResponseForbidden` with the 403 template, "Eroare adaugare produse" and "Nu ai voie să adaugi instrumente muzicale" | `views.adauga_instrument`: `request.user.has_perm("instruments.add_instrument")` |
| A group "Administratori_site" with every permission; only they open `/log` and `/info` | made after `migrate`, with every permission there is (models added later get theirs at the next `migrate`). `views.doar_administratori_site` guards `/info`, `/log` and a visit's page `/accesare<id>` |
| Links to `/info`, `/log` and the add form in the menu only for those who may open them | `context_processors.pagini_staff`: the menu's Site entry lists only the pages this account may open, and doesn't show at all for visitors and customers. The footer's "This site" column is for Administratori_site only; "Add an instrument" above the instruments, for whoever may add them |

The groups are made by code, after every `migrate` (the `post_migrate` signal, `apps.py`), so a new database has them and they keep up with new models. They can still be changed in the admin, under Groups. Being added to any of the three makes an account staff, so it can log in to the admin: that's a flag on the account, which a group can't give (`semnale.grup_nou_staff`).

The Site entry also lists Promotions (lab 7) for whoever may add promotions, and the contact messages and the admin for staff.

## 4. Task 3: the offer

The banner is on the site's lab version only (docs/versiuni.md): press "Switch to the lab version" at the bottom of the page first.

| Requirement | Where |
|---|---|
| A permission `vizualizeaza_oferta` | `Promotie.Meta.permissions` in `models.py`: "Can see the 50% off offer" |
| An animated banner, "oferta reducere 50%", at random (30%), only for logged-in users, with JavaScript in the browser | the home page has it only for a logged-in account, hidden; `static/js/oferta.js` shows it when `Math.random() < 0.3`. It drops in, a light crosses it every few seconds and the "50%" pulses; with reduced motion set in the system, it only fades in |
| A click gives the permission and opens the page `oferta` | the banner is a form's button: `POST /oferta/primeste` adds the permission to the account, then redirects to `/oferta` |
| The permission goes at log out | `semnale.fara_oferta`, on the `user_logged_out` signal. Also at the next login, for a session that ran out without a log out |
| Without it, `/oferta` gives the 403 page: "Eroare afisare oferta", "Nu ai voie să vizualizezi oferta" | `views_oferta.oferta` |

The offer's page: half price on a setup in the shop's workshop, with the services' prices from the database, halved, and a code to show. With the site in Romanian, the banner's text is the lab's.

## 5. Task 4: blocked accounts and moderators

| Requirement | Where |
|---|---|
| `blocat` (false by default) and `data_blocarii` on the user, not in Profile | `User` in `models.py` |
| A group Moderatori | made after `migrate`, like the others |
| They can open the admin | the group makes its accounts staff (above) |
| They can see the users | the model's own `view_user` permission |
| On a user's page, they can change the names, the email, and block or unblock; nothing else | `change_user`, plus `blocheaza_utilizatori` (a permission of `User`, for the block). `UserAdmin.get_fieldsets()` and `get_readonly_fields()` show them the username, the names and email, the block, and a few read-only facts about the account; only the names, email and block can be changed. The profile and employee sections are hidden |
| `data_blocarii` empty at first, set to now when blocked, empty again when unblocked, never typed | `User.save()`; read-only in the admin |
| An email when blocked, and when unblocked | `User.save()` sees the change and sends `emailuri.cont_blocat()` or `cont_deblocat()`, once the change is saved |
| Blocked users in another colour in the list | the "blocked" column marks them, and `css/admin.css` greys their rows (`tr:has(.utilizator-blocat)`) |
| A blocked user can't log in, and is told so | `LoginForm.confirm_login_allowed()`: "Your account has been blocked by a moderator". Google and GitHub refuse it too |

Two more rules, for safety: a moderator can't change staff accounts or their own, and can't change anyone's password (the admin's password page gives them the 403 page). With an email they could change, a moderator could otherwise change an administrator's email, ask for a new password and take the account over.

A user blocked while logged in is logged out at their next page (`middleware.ConturiBlocateMiddleware`).

## 6. For the presentation

- **403**: open `/interzis` logged out: "Salut preastimate anonim", "Eroare 403". Reload it five more times: the count goes up, and past 5 the red warning shows. Log in: "Salut" and your username.
- **Adding instruments**: log in as `client` and open `/produse/adauga`: "Eroare adaugare produse". As `produse`: the form, and "Add an instrument" in the Site menu.
- **/info and /log**: as `produse`, the Site menu has no Server info or Visit log, and the addresses give the 403 page. As `site`, both are in the menu and in the footer.
- **The offer**: switch to the lab version (the button at the bottom), log in and reload the home page a few times: about one time in three, the banner. Click it: the offer's page. Log out, log in, open `/oferta`: "Eroare afisare oferta". (To see the banner at once, run `document.querySelector("[data-banner-oferta]").hidden = false` in the browser's console.)
- **The admin**: as your admin account, Users → Add user: a username and a password, Save; the page that opens has the extra fields.
- **Moderators**: log in to the admin as `moderator`. Open `client`: only the names, the email and "Blocked" can be changed. Tick Blocked and save: the row turns grey, "blocked on" has the date, and `client` gets an email (in the terminal). Log in as `client` on the site: "Your account has been blocked by a moderator". Open `site` as the moderator: read-only.
- The tests should end with `OK` (306 tests).

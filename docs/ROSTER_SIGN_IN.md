# Optional sign-in through a site's people list

By default only Microsoft accounts holding the Azure `studio_editor` role can use Studio. Studio can also
accept an **emailed six-digit code** for people on another site's people list, such as a blog's family and
admin roster. It is off unless `STUDIO_ACCESS_URL` is set, and the Microsoft sign-in keeps working either way.

## How it works

- The people list and the code emails live on the other site. Studio only asks it who a request is:
  `GET <STUDIO_ACCESS_URL>?view=me` with the person's `X-Member-Session` header, and accepts the roles in
  `STUDIO_EDITOR_ROLES` (default `blog-admin,site-admin`). The answer is cached for 30 seconds; if the other
  site is unreachable, nobody is let in by this route.
- Sign-in is forwarded by Studio's own `/api/studio-signin` (only `start`, `verify`, `signout`,
  `signout_all`), so the browser never calls the other site directly and no cross-site (CORS) setup is needed.
- The browser keeps the token in `localStorage` (`studio-session`) and sends it as `X-Member-Session`.
- An `<img>` cannot send headers, so photo addresses in draft responses carry a signed `?m=` token that
  lasts 12 hours (`STUDIO_MEDIA_SECRET`, 32+ characters). Stored drafts never contain it: it is stripped
  from every request body before validation and added to every response. Without the secret, tokens are off.
- Routes in `staticwebapp.config.json` are open to everyone; the API checks every request itself.

## Settings (Static Web App application settings)

| Setting | Meaning |
| --- | --- |
| `STUDIO_ACCESS_URL` | The other site's sign-in API, e.g. `https://www.example.com/api/access-session` |
| `STUDIO_MEDIA_SECRET` | New random value, 32+ characters, signs photo addresses |
| `STUDIO_EDITOR_ROLES` | Optional. Comma-separated roles allowed to edit |

Rotating `STUDIO_MEDIA_SECRET` only makes already-open pages reload their photos. Tests:
`tests/test_studio_access.py` and the session-header case in `tests/test_studio_requests.cjs`.

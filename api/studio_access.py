# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Clint and Liz DuBois. See LICENSE and NOTICE.md.
"""Optional sign-in through a site's people list, next to the Azure studio_editor role.

Off unless STUDIO_ACCESS_URL is set (for example https://www.chezduboistravels.com/api/access-session). With it,
an editor may sign in by an emailed six-digit code instead of a Microsoft account. The people list and the code
emails live on that site; this app only asks it who a request is and trusts nothing the browser claims:

  * the browser sends the site's session token as the X-Member-Session header;
  * this server asks STUDIO_ACCESS_URL?view=me with that header and accepts roles in STUDIO_EDITOR_ROLES
    (default blog-admin, site-admin);
  * sign-in itself is forwarded by this server (api/studio-signin), so the browser never needs cross-site access.

Browsers cannot send a header on <img> requests, so photo addresses in draft responses carry a short-lived signed
?m= token (STUDIO_MEDIA_SECRET, 32+ characters). Stored drafts never contain it: it is stripped from every
request body before validation and added to every response. Without the secret, tokens are off and only
the Azure sign-in works for photos.
"""
import hashlib
import hmac
import os
import re
import time

import requests

MEDIA_TOKEN_SECONDS = 12 * 3600
ROLE_CACHE_SECONDS = 30
_ROLE_CACHE = {}   # sha256(token) -> (expires_at, allowed)

_ADDRESS = r'/api/story-media/[0-9a-f-]{36}/[0-9a-f-]{36}(?:/thumbnail)?'
_TOKEN_QUERY = r'\?m=[0-9]+\.[0-9a-f]{32}'
_SIGN = re.compile('(' + _ADDRESS + r')(?=[\\"\'<>\s]|$)')
_STRIP = re.compile('(' + _ADDRESS + ')' + _TOKEN_QUERY)
_PARTS = re.compile(r'^/api/story-media/([0-9a-f-]{36})/([0-9a-f-]{36})(/thumbnail)?$')


def access_url():
    return os.environ.get('STUDIO_ACCESS_URL', '').strip()


def editor_roles():
    raw = os.environ.get('STUDIO_EDITOR_ROLES', 'blog-admin,site-admin')
    return {r.strip() for r in raw.split(',') if r.strip()}


def media_secret():
    value = os.environ.get('STUDIO_MEDIA_SECRET', '')
    return value if len(value) >= 32 else None


# ---- who is this request ---------------------------------------------------------

def roster_editor(req):
    """True when the request carries a session token the people list says belongs to an editor."""
    url, token = access_url(), req.headers.get('x-member-session', '')
    if not url or not token or len(token) > 2000:
        return False
    key = hashlib.sha256(token.encode()).hexdigest()
    cached = _ROLE_CACHE.get(key)
    now = time.time()
    if cached and cached[0] > now:
        return cached[1]
    allowed = False
    try:
        reply = requests.get(url, params={'view': 'me'}, headers={'X-Member-Session': token}, timeout=6)
        if reply.ok:
            allowed = reply.json().get('role') in editor_roles()
    except (requests.RequestException, ValueError):
        return False   # fail closed, and do not cache a failure
    if len(_ROLE_CACHE) > 500:
        _ROLE_CACHE.clear()
    _ROLE_CACHE[key] = (now + ROLE_CACHE_SECONDS, allowed)
    return allowed


def forget_token(token):
    _ROLE_CACHE.pop(hashlib.sha256(str(token).encode()).hexdigest(), None)


def forward(method, payload=None, token=None, user_agent=None):
    """Pass a sign-in step to the people-list site. -> (status, json). Only these actions go through."""
    url = access_url()
    if not url:
        return 503, {'error': 'Email sign-in is not set up.'}
    headers = {}
    if token:
        headers['X-Member-Session'] = token
    if user_agent:
        headers['User-Agent'] = user_agent
    try:
        if method == 'GET':
            reply = requests.get(url, params={'view': 'me'}, headers=headers, timeout=10)
        else:
            reply = requests.post(url, json=payload, headers=headers, timeout=10)
        return reply.status_code, reply.json()
    except (requests.RequestException, ValueError):
        return 503, {'error': 'Sign-in is temporarily unavailable. Please try again later.'}


# ---- signed photo addresses --------------------------------------------------------

def _mac(secret, draft, photo, variant, expires):
    return hmac.new(secret.encode(), f'{draft}/{photo}/{variant}/{expires}'.encode(), hashlib.sha256).hexdigest()[:32]


def make_token(draft, photo, variant, now=None):
    secret = media_secret()
    if not secret:
        return None
    expires = int((now or time.time()) + MEDIA_TOKEN_SECONDS)
    return f'{expires}.{_mac(secret, draft, photo, variant or "", expires)}'


def valid_token(draft, photo, variant, token, now=None):
    secret = media_secret()
    try:
        expires_text, mac = str(token).split('.', 1)
        expires = int(expires_text)
    except (ValueError, AttributeError):
        return False
    if not secret or expires <= (now or time.time()):
        return False
    return hmac.compare_digest(mac, _mac(secret, draft, photo, variant or '', expires))


def sign_text(text):
    """Add ?m= to every studio photo address in a JSON string (HTML inside it included)."""
    if not media_secret():
        return text

    def add(match):
        parts = _PARTS.match(match.group(1))
        token = make_token(parts.group(1), parts.group(2), 'thumbnail' if parts.group(3) else '')
        return f'{match.group(1)}?m={token}'
    return _SIGN.sub(add, text)


def strip_tokens(value):
    """Remove ?m= tokens from every string in a request body (recursively), so stored drafts stay clean."""
    if isinstance(value, str):
        return _STRIP.sub(r'\1', value)
    if isinstance(value, list):
        return [strip_tokens(v) for v in value]
    if isinstance(value, dict):
        return {k: strip_tokens(v) for k, v in value.items()}
    return value

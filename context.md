# Story Studio context

Public snapshot of the project's current state. Operational history and deployment specifics are kept in the
owners' private notes, not in this repository. Replace this file when the state changes; do not append to it.

## What it is

A standalone authoring tool for blog stories: a browser editor (CKEditor 5, community version 48.5.2 under its
GPL option), an Azure Functions API in Python, photo preparation, and a manual GitHub publisher. Drafts and
original photos stay private in Azure storage; publishing copies a reviewed story and its web-sized photos into
the target blog's repository, which then builds and deploys itself.

Licensed GPL-2.0-or-later (see `LICENSE`, `NOTICE.md`). Every source file carries a license header and
`tests/test_license_notices.py` enforces it. The editor page links to `source.html`, which points at the
release whose source ZIP matches what is served.

## What it does

Drafts list and autosave, with version history and restore. Photo library (Available and Used tabs), selection,
insertion, galleries and arrangements, crop and edit copies that never touch the original, cover choice,
photo metadata viewer, phone preview, story planning tools, import of an existing post, unpublish with an
optional re-announcement. Photos: JPEG, PNG, WebP, HEIC/HEIF and Nikon NEF are accepted; the server makes the
web copy and thumbnail and strips location data.

## Access

Microsoft sign-in through Azure Static Web Apps, with the `studio_editor` role. Optional: an emailed
six-digit code through another site's people list, off unless `STUDIO_ACCESS_URL` is set; see
`docs/ROSTER_SIGN_IN.md`. The API checks every request itself; the routes do not rely on edge rules.

## Configuration and running

Settings are server-only application settings; see `docs/SETUP.md` and `local.settings.example.json`. No
credentials, invitations or contact details belong in this repository.

- Tests: `python -m unittest discover -s tests`, and each `tests/*.cjs` with Node.
- Build: `python tools/build_studio.py` (creates `site/` and packages the shared validator into `api/`).
- Deploy: `.github/workflows/deploy-studio.yml`, on a push to `main` that changes code, or by hand. Pushes that
  only change documentation do not deploy.
- Release: after any change to code the browser receives, cut a new release with the source ZIP
  (`tools/package_source.py`) and update the link in `source.html`, so the source offer matches what is served.

## Open items

- HEIC/HEIF verification with a real iPhone photo on a deployed copy; end-to-end check of unpublish and
  re-announce.
- Keep third-party notices current when dependencies change (`NOTICE.md`).

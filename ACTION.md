# Releasing Growth rings as a GitHub Action

This folder is already a working action (`action.yml`), so other people can plant their
own tree with one workflow file. To publish it:

1. Create a new public repository, for example `your-username/growth-rings`.
2. Copy in `action.yml`, `scripts/`, `fonts/`, `requirements.txt`, `SETUP.md` and this file.
   Replace `your-username` in `action.yml` (`author`) and below.
3. Commit, then tag a release:
   ```sh
   git tag v1 && git push origin v1
   ```
4. On GitHub, open **Releases → Draft a new release**, pick `v1`, and tick
   **Publish this Action to the GitHub Marketplace**.

## How someone uses it

In their own profile repository (`their-username/their-username`), they add
`.github/workflows/grow-rings.yml`:

```yaml
name: Grow rings
on:
  schedule:
    - cron: "23 3 * * *"
  workflow_dispatch:
  issues:
    types: [opened]

permissions:
  contents: write
  issues: write

jobs:
  grow:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: your-username/growth-rings@v1
        with:
          featured: repo-one, repo-two, repo-three
          guestbook: true
          seasons: true
          archive: true
```

and these two lines in their `README.md`, where the drawing goes:

```html
<!-- rings:start -->
<!-- rings:end -->
```

## Inputs

| Input | Default | What it does |
|---|---|---|
| `token` | `github.token` | Reads contribution history. A PAT with `read:user` adds private contributions. |
| `featured` | pinned repos | Comma-separated repos drawn as knots and branch cards. |
| `guestbook` | `true` | Carve authors of "Carve…" issues into the bark. |
| `seasons` | `true` | Dress the drawing for the time of year. |
| `hemisphere` | `north` | `south` flips the seasons. |
| `archive` | `true` | Keep `rings/<year>.svg` and year-end cards. |
| `name`, `tagline`, `location`, `status` | from GitHub | Text on the drawing. |
| `commit` | `true` | Commit and push the result. |

Inputs override `profile.config.json` when both are set.

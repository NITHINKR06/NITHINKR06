# Setting up the stump profile

Your profile README draws itself once a day from your GitHub data:

- **The stump.** Rings are your past years, the outer ring is this year with one tower per day, roots are your skills and flags mark where your projects began.
- **Tech stack.** One stack of blocks per skill: the language at the base, your tools on top.
- **Get in touch.** Your contact links.
- **Your snake** stays exactly as you wrote it, below everything else.

## 1. Clear out the old tree

In your `NITHINKR06/NITHINKR06` repository, delete what the earlier wood version added:

- `.github/workflows/grow-rings.yml` and `.github/workflows/draw-profile.yml`, if they are there
- `action.yml`, `ACTION.md`, `scripts/`, `fonts/`
- the drawings it made: `rings/`, `cards/` and any `*.svg` files in the repository root

Keep `.github/workflows/snake.yml`. It makes your snake.

## 2. Copy in these files

Copy everything from this folder into the repository root:

```
README.md                      replaces your README (your snake block is already at the bottom)
profile.config.json            your details: edit this, see step 3
requirements.txt
scripts/                       the drawing code
fonts/                         Newsreader, under the SIL Open Font License (fonts/OFL.txt)
.github/workflows/profile.yml  redraws the profile every day
```

## 3. Check `profile.config.json`

These parts came from your public profile, so they should already be right: your login, your six pinned repositories and your LinkedIn and portfolio links.

**Check these before you push. They are my guesses:**

- **`skills`.** The tools in each stack (Burp Suite, PyTorch, MongoDB, …) are examples. Replace them with what you really use. `base` is the language each skill is built on, and its block is thicker when more of your code is in that language.
- **`projects`.** Change the `skills` on each project if needed. They decide which roots each project's flag belongs to. `tagline` is the short line on the flag; leave it empty to use the repository's description.
- **`contact`.** Email and Résumé are empty, so they are hidden. Fill in `value` (what is shown) and `url` (where it links). An email address on its own becomes a `mailto:` link.
- **`status`.** "Open to internships" is a guess. Change it or set it to `""` to hide the line.
- **`theme`.** Use `"blueprint"` or `"timber"`.

## 4. Let the workflow write to your repository

Go to **Settings → Actions → General → Workflow permissions**, choose **Read and write permissions**, then save.

## 5. Push

Commit and push. Because `profile.config.json` changed, the **Draw profile** workflow starts by itself. You can also go to **Actions → Draw profile → Run workflow**.

After about a minute it commits the drawings into `dist/` and fills in the top of `README.md`. From then on it redraws every day at 02:17 UTC.

### Optional: count private contributions

By default only public contributions are counted. To count private ones too, follow these steps:

1. Create a classic token at <https://github.com/settings/tokens> with only the `read:user` scope.
2. Add it as a repository secret named `PROFILE_TOKEN`.

Never put the token in a file.

## Your snake

Your snake block sits below the generated part of the README, and the generator never touches it.

As written, its three links point to `platane/snk`, which is the snake tool's own demo, so it shows that author's contributions. Your `snake.yml` already saves your own snake to the `output` branch of your repository. To show yours, change `platane/snk` to `NITHINKR06/NITHINKR06` in those three links.

## Hover

The stump and tech stack react to the mouse:

- A tower rises and shows its date while the others sink.
- A skill lights up its projects.
- A tech block lifts.

GitHub's profile page shows README images without hover. Clicking the stump opens it on its own, where hover works.

## Trying it on your computer (optional)

You don't need to do this, because the workflow does everything.

```bash
pip install -r requirements.txt
python scripts/profile.py --demo                               # sample data, no token
GITHUB_TOKEN=$(gh auth token) python scripts/profile.py        # your real data
```

Then open `dist/stump-blueprint.svg` in a browser.

The workflow uses Python 3.12. On a very new Python, such as Fedora's 3.15, `uharfbuzz` may have no ready-made build yet. If `pip install` fails, use a Python 3.12 virtual environment.

## What each file does

| File | Job |
|---|---|
| `scripts/profile.py` | Reads your GitHub data, draws everything into `dist/` and updates the README between the `profile:start` and `profile:end` markers |
| `scripts/stump.py` | The stump |
| `scripts/sections.py` | Tech stack and contact links, in dark and light versions |
| `scripts/typeset.py` | Turns text into shapes so the drawings look the same everywhere (GitHub blocks web fonts inside images) |

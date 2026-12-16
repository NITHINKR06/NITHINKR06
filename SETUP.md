# Growth rings: setup

Your GitHub history drawn as a cross-section of a tree, redrawn every day by your own
GitHub Action. No outside services.

- **Rings.** One per year since you joined. Busier years grow wider rings, and each ring
  bulges where that year was busiest. Old years darken into heartwood; this year is a pale
  ring still growing toward today.
- **The crack.** Your longest break runs in from the bark to the year it happened.
- **Knots.** Each featured repo leaves a knot in the ring for the month you created it,
  with its branch trace running out to the bark. Below the tree, each repo becomes a small
  branch cross-section grown from its own commit history.
- **Guestbook.** A "Carve your name in this tree" link opens a ready-made issue. On its next
  run (within minutes) the Action carves the issue author's username into the bark, thanks
  them and closes the issue. When the bark is full, the oldest names weather away from the
  drawing but stay listed in `GUESTBOOK.md`.
- **Seasons.** Blossom in spring, leaf shadows in summer, falling leaves in autumn, snow in
  winter, and a green shoot in the week of your GitHub anniversary.
- **Rings archive.** `rings/<year>.svg` shows the tree at the end of each finished year,
  with a gallery in `rings/README.md`. On the first run after a year ends, a 1280×640
  year-end card is saved to `cards/<year>.png`, ready to post.

## Install

1. Create a public repository named exactly like your GitHub username.
2. Copy everything from this folder into it and push to `main`.
3. **Settings → Actions → General → Workflow permissions:** choose
   **Read and write permissions**.
4. **Settings → General → Features:** make sure **Issues** is ticked (the guestbook needs it).
5. **Actions** tab → **Grow rings** → **Run workflow**. After that it runs daily, and
   whenever someone opens a "Carve…" issue.

## Personalise

Edit `profile.config.json`. Blank fields fall back to your GitHub profile.

| Field | What it does |
|---|---|
| `login` | Your username. Only used when you run the script on your own computer. |
| `name` | Name on the drawing. Blank uses your GitHub name. |
| `tagline` | Line under your name. Blank uses your GitHub bio. |
| `location` | Blank uses your GitHub location. |
| `status` | An extra line, such as "Open to new projects". Blank hides it. |
| `featured` | Repo names to draw as knots and branch cards, in order (up to 6). Empty uses your pinned repos. |
| `guestbook` | `false` turns off carving and hides the link. |
| `guestbookBlock` | Usernames that won't be carved. |
| `seasons` | `false` keeps the drawing the same all year. |
| `hemisphere` | `"south"` flips the seasons. |
| `archive` | `false` turns off `rings/` and the year-end card. |

Edit the links below the `rings:end` marker in `README.md`; the generator only rewrites
the part between the markers.

## Guestbook: what it does and doesn't do

- Only the issue **author's own username** is carved. The issue's title and text are never
  drawn, so nobody can write anything else into your tree.
- Bots, repeat visitors and names in `guestbookBlock` aren't carved; each gets a short
  reply and the issue is closed.
- To remove a name, delete its entry from `guestbook.json` and push.

## Private contributions

The built-in token only sees public activity. To count private contributions, create a
classic personal access token with the `read:user` scope, add it as a repository secret
named `PROFILE_TOKEN`, and turn on "Include private contributions on my profile" in your
GitHub profile settings. The guestbook always uses the repository's own token.

## Preview on your computer

```sh
pip install -r requirements.txt
python scripts/generate.py --demo --repo-root /tmp/preview       # made-up history
GITHUB_TOKEN=ghp_... python scripts/generate.py --repo-root .     # your real history
python scripts/generate.py --demo --repo-root /tmp/p --today 2026-07-01   # see summer
```

Typeface: Newsreader by Production Type, SIL Open Font License (`fonts/OFL.txt`).

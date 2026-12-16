# Setting up your drawn profile

1. Create a public repository named exactly like your GitHub username.
2. Copy everything from this folder into it and push to `main`.
3. Open **Settings → Actions → General → Workflow permissions** and choose **Read and write permissions**.
4. Open the **Actions** tab and run **Draw profile** once. It redraws every six hours after that.

## Personalise

Edit `profile.config.json`. Blank fields fall back to your GitHub profile.

| Field | What it does |
|---|---|
| `login` | Your username. Only used when you run the script on your own computer. |
| `name` | Name shown in the drawing. Blank uses your GitHub name. |
| `tagline` | Line under your name. Blank uses your GitHub bio. |
| `location` | Blank uses your GitHub location. |
| `status` | Red-pencil note, such as "Open to new projects". Blank hides it. |
| `featured` | Repo names for the cards, in order. Empty uses your pinned repos. |
| `excludeLanguages` | Languages left out of the language sheet. |

Edit the links below the `profile:end` marker in `README.md`. The generator only rewrites the part between the markers.

## Private contributions

The built-in token only sees public activity. To include private contributions, create a classic personal access token with the `read:user` scope, add it as a repository secret named `PROFILE_TOKEN`, and turn on "Include private contributions on my profile" in your GitHub profile settings.

## Preview on your computer

```sh
pip install -r requirements.txt
python scripts/generate.py --demo                  # made-up data, no network
GITHUB_TOKEN=ghp_... python scripts/generate.py    # your real data
```

Fonts: Archivo by Omnibus-Type, SIL Open Font License (see `fonts/OFL.txt`).

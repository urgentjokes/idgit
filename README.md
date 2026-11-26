# idgit

**idgit** translates plain-English instructions into accurate, idiomatic `git` commands using Gemini AI — aware of your current branch, remotes, staged/unstaged diffs, and recent commit style. For example, if you enter

`$ idgit stage all changed files, commit them, and push to origin. Commit message: "Initial commit"`

The script returns:

````Proposed git commands:
  1. git add -a
  2. git commit -m "Initial commit"
  3. git push origin main

Run these commands? [Y/n/c/e/?]
````

## Quick Start

```bash
idgit commit all changes, and push to the remote repo.
```

More examples:

```bash
idgit create a new branch called feat/oauth and switch to it
idgit undo the last commit but keep my changes staged
idgit show commits from the last 2 weeks touching auth
idgit -p squash the last 3 commits
idgit -y stage all modified python files
```

> **Tip (zsh):** If your plain-English prompt contains `?` or `*` without quotes, either wrap the prompt in quotes or add `alias idgit='noglob idgit'` to `~/.zshrc`.

## Execution Modes

`idgit` supports three execution modes, configurable globally or per command:

| Mode | Default? | CLI Flag | Behavior |
| :--- | :---: | :--- | :--- |
| `confirm` | **Yes** | `-c`, `--confirm` | Displays the generated command(s) + explanation and prompts `[Y/n/c/e/?]` (`y` = run, `n` = cancel, `c` = copy to clipboard, `e` = edit in `$EDITOR`). Destructive commands show a warning and default to `N`. |
| `print` | No | `-p`, `-n`, `--print`, `--dry-run` | Prints generated command(s) without running them. Outputs clean raw commands when piped (e.g. `idgit -p ... \| pbcopy`). |
| `execute` | No | `-y`, `--yes`, `--execute` | Runs generated command(s) immediately without prompting, stopping on the first non-zero exit code. |

## Configuration

View your active configuration:

```bash
idgit config
```

Change your default settings (saved in `~/.config/idgit/config.json` with `0600` permissions):

```bash
# Switch default behavior between confirm, print, and execute
idgit config mode confirm
idgit config mode print
idgit config mode execute

# Untracked files are ignored by default; toggle whether to include or ignore them
idgit config untracked off   # default (also accepts `ignore`)
idgit config untracked on    # include untracked files (also accepts `include`)

# Or override per command with -u / --untracked or --no-untracked
idgit -u commit all changes, and push to the remote repo.

# Toggle automatic git repository context inspection (branch, remotes, status, diff)
idgit config context on
idgit config context off

# Change the Gemini model
idgit config model gemini-3.8-flash

# Update your API key
idgit config api-key YOUR_GEMINI_API_KEY
```

### Models

Run `idgit models` to list compatible text/code models (or `idgit models --all` to include audio/image/legacy models):

```bash
idgit models
idgit models --all

# Override the model for a single command
idgit --model gemini-3.5-flash-lite show the last commit
```

Configuration precedence (highest to lowest):
1. Command-line flags (`-c`, `-p`, `-y`, `-u`/`--untracked`, `--no-untracked`, `--no-context`, `--model`, `--api-key`)
2. Environment variables (`IDGIT_API_KEY` / `GEMINI_API_KEY`, `IDGIT_MODE`, `IDGIT_UNTRACKED`, `IDGIT_CONTEXT`, `IDGIT_MODEL`)
3. User config file (`~/.config/idgit/config.json`)
4. Gitignored `.env` / `config.json` in the `idgit` directory

## Installation

Zero third-party dependencies — requires only **Python 3.9+** and `git`.

```bash
chmod +x /Users/davefriedman2023/developer-stuff/idgit/idgit
ln -sf /Users/davefriedman2023/developer-stuff/idgit/idgit ~/.local/bin/idgit
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

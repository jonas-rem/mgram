---
name: release
description: >
  Guide a PyPI and GitHub release of mgram. Use when the user asks to cut,
  bump, tag, or publish a release of this repository.
---

# Release mgram

Walk through these steps in order. Stop and ask the user before making
irreversible changes (especially pushing commits or tags).

## 1. Preflight

Verify the repository state:

```sh
git status --short
git branch --show-current
git fetch origin main --tags
git rev-list --left-right --count HEAD...origin/main
```

Require:
- On branch `main`, clean working tree, and synced with `origin/main` (not
  behind).
- Check recent commits since the last tag (or full log if no tags exist yet):
  ```sh
  LAST_TAG=$(git describe --tags --abbrev=0 2>/dev/null || true)
  if [ -n "$LAST_TAG" ]; then
    git log "${LAST_TAG}..HEAD" --oneline
  else
    git log --oneline -n 20
  fi
  ```
- If no tags exist yet, remind the user that PyPI Trusted Publishing (Pending
  Publisher for `mgram`, workflow `release.yml`, environment `pypi`) and the
  GitHub `pypi` environment must exist before pushing the first tag.

## 2. Choose and set the version

Show the current version from `pyproject.toml` and propose the next SemVer
version based on the commits since `$LAST_TAG` (keep `0.1.0` for the first
release unless the user prefers otherwise). Ask the user to confirm the target
version `X.Y.Z`.

If `X.Y.Z` differs from `pyproject.toml`, update both `pyproject.toml` and
`uv.lock`:

```sh
uv version X.Y.Z
```

Check `git diff pyproject.toml uv.lock`.

## 3. Run release checks

If `pyproject.toml` was updated, commit the version bump first so
`make release-check` verifies a clean tree:

```sh
git add pyproject.toml uv.lock
git commit -s -m "release: vX.Y.Z"
```

Run the full local release check:

```sh
make release-check
```

Do not continue if `lint`, `test`, `html`, `uv build`, `twine check --strict`,
or the isolated wheel smoke test fails.

## 4. Tag and confirm push

Create an annotated tag matching `pyproject.toml`:

```sh
git tag -a "vX.Y.Z" -m "Release vX.Y.Z"
```

Show the commit(s) and tag about to be pushed:

```sh
git log --oneline origin/main..HEAD
git show --no-patch "vX.Y.Z"
```

Ask for explicit confirmation before running:

```sh
git push origin main "vX.Y.Z"
```

## 5. Verify the release

After pushing, tell the user to check:
- GitHub Actions `Release` workflow (`.github/workflows/release.yml`) completes
  `build` -> `publish` -> `github-release`.
- Package page on `https://pypi.org/project/mgram/X.Y.Z/`.
- GitHub Release at `https://github.com/jonas-rem/mgram/releases/tag/vX.Y.Z`.

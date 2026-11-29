# Contributing to GTKDraw

Thanks for taking the time. Bug reports, translations and pull requests are all
welcome. By taking part you agree to follow the [code of conduct](CODE_OF_CONDUCT.md).

## Reporting a bug

Open an [issue](https://github.com/durguto/gtkdraw/issues/new/choose) and include:

- how you installed GTKDraw (snap or source) and its version, from the About window
- your Ubuntu or distribution version and desktop
- the steps that lead to the problem, and what you expected instead

If GTKDraw was started from a terminal, any output it printed helps too. For
security problems, follow [SECURITY.md](SECURITY.md) instead of opening an issue.

## Running from source

Follow the "Install" section of the [README](README.md). After changing anything
under `web/src`, rebuild the canvas with `npm run build` in `web/`. Python changes
take effect the next time you start `python3 -m gtkdraw`.

Before sending a change, check that:

- `ruff check gtkdraw` passes (the rules are in `pyproject.toml`)
- the canvas builds with `npm ci --ignore-scripts && npm run build`
- you tried the change in the app, in both the light and the dark style

Changes to file handling (saving, renaming, moving, trashing) deserve extra care:
GTKDraw must never lose a drawing or silently overwrite one.

## Branches and pull requests

`main` is always in a releasable state and is protected: changes reach it through
pull requests, and the CI checks must pass.

1. Fork the repository, or create a branch if you have write access. Name it after
   the change, for example `fix-pinch-zoom` or `add-german-translation`.
2. Keep each pull request to one topic. Rebase on `main` rather than merging it in.
3. Describe what changed and how you tested it. Screenshots help for UI changes.

Pull requests are squashed or rebased when merged, so the history stays linear.

## Commit messages

Write the subject in the imperative, without a trailing period, and keep it under
about 70 characters: "Fix pinch zoom on high resolution touchpads", not "fixed
zoom". Explain the why in the body if it is not obvious from the change.

## Translations

The interface is in English. A translation is one JSON file in `gtkdraw/locale/`,
named after the language code (`de.json`, `pt_BR.json`), that maps each English
string to the translated one. [`tr.json`](gtkdraw/locale/tr.json) is a complete
example. Strings missing from a file fall back to English.

## Releases

GTKDraw follows [Semantic Versioning](https://semver.org). The version number lives
only in `gtkdraw/__init__.py`; the About window and the snap read it from there.

To make a release:

1. Set the new version in `gtkdraw/__init__.py`.
2. Move the entries under "Unreleased" in [CHANGELOG.md](CHANGELOG.md) to a new
   section for that version, with the date.
3. Commit as "Release X.Y.Z", then tag it: `git tag -a vX.Y.Z -m "GTKDraw X.Y.Z"`.
4. Push the commit and the tag, and publish a GitHub release with the changelog
   section as its notes.
5. Build the snap with `snapcraft pack`, upload it, and promote it from `edge`
   through `beta` to `stable` once it has been tried.

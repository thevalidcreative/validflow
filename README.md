# ValidFlow

ValidFlow sorts your files by rules you can preview and undo. It watches folders such as Downloads, waits for each file to finish arriving, then moves, renames, copies, zips or bins it. It runs on your own computer and doesn't send anything anywhere.

![The overview: recently sorted files, each with an undo button, beside suggested rules](docs/screenshots/overview.png)

> **Version note:** this page describes the code in this repository. The installers on the [Releases](https://github.com/thevalidcreative/validflow/releases) page are still v1.5.6, which has none of the safety features below. Until a new release is out, [build it yourself](#build-it-yourself).

## What it does

- **Rules with and/or conditions.** Match on name, file type, kind, size, age, text inside the file, folder, or the website it was downloaded from. Group conditions to mix "all" and "any".
- **Steps in order.** Move, copy, rename with a pattern, zip, put in the bin, or leave alone. Folder paths can include details: `~/Documents/Invoices/{modified:%Y}`.
- **Live preview.** The rule builder shows which of your files match, why, and where they would go, before you save.
- **Organise existing files.** See the whole plan for a folder, untick what you want left out, then run it.
- **Undo.** Every change is in the activity list. Undo one file or a whole batch.
- **Clean up.** Find exact duplicates, and large or old files. At least one copy of a duplicate always stays.
- **Several folders**, each with or without its subfolders, plus an optional regular check for rules about age.
- **Ready-made rules**, and import and export as a file. Imported rules arrive switched off.
- **Suggested rules**, worked out on your computer from file names and types. This is simple pattern counting, not AI.
- **Stays out of the way.** System tray, pause, quiet hours, start at login, notifications.
- **Light and dark themes**, full keyboard use, and shortcuts (`Ctrl`/`⌘` + `1` to `5` for pages, `N` for a new rule, `/` to search activity).

![The rule builder, with a preview of the matching file, its new name and its destination](docs/screenshots/rule-builder.png)

![The overview in the dark theme](docs/screenshots/overview-dark.png)

Screenshots show the real app with sample files.

## How it protects your files

- It never overwrites a file. If the name is taken, the new file becomes `report (1).pdf`.
- It waits until a download is complete and has stopped changing.
- Moves between drives are copied and checked before the original goes.
- Each change is written to the history before the file is touched, so a crash halfway can be sorted out at the next start.
- It doesn't permanently delete. Binned files stay in ValidFlow's own bin, where you can undo, and then go to your system's recycle bin (after 30 days unless you change it).
- It skips hidden files, links, app bundles and code projects, and refuses to watch system folders.
- A file is handled once by each rule, so rules can't chase each other in a loop.

## Limits

- It can't read scanned pages or photos. "Contents" works on text, PDF and Office files that hold real text.
- "Downloaded from" only works when the browser saves the address with the file.
- Undo can't find a file you have since moved or renamed yourself. It tells you instead of guessing. Undoing a copy or zip that you edited keeps your edited version.
- The app isn't code-signed, so Windows and macOS warn you the first time. It doesn't update itself.
- Some Linux desktops, such as plain GNOME, don't show tray icons. Open ValidFlow again to bring the window back.

## Upgrading from v1

Your rules, watched folder and error history are carried over the first time the new version starts. The old database is copied to `validflow.before-v2.db` first and its tables are left as they were. Two things change:

- "Delete" rules now use the bin.
- If the old version's engine is still running in the background, ValidFlow asks you to restart your computer, so the two don't sort the same files.

Data is kept in `Documents/ValidFlow`.

## Install

Download the installer for your system from [Releases](https://github.com/thevalidcreative/validflow/releases). See the version note above.

- **Windows:** if SmartScreen appears, choose **More info**, then **Run anyway**.
- **macOS:** open the app once, then go to **System Settings → Privacy & Security** and choose **Open Anyway**. macOS also asks before ValidFlow can read folders such as Downloads.
- **Linux:** `.deb`, `.rpm` and `.AppImage` are available.

## Build it yourself

You need [Node.js 22](https://nodejs.org), [uv](https://docs.astral.sh/uv/) (it installs Python for you), [Rust](https://rustup.rs) 1.85 or newer, and [Tauri's system libraries](https://tauri.app/start/prerequisites/).

```bash
npm run setup    # install everything
npm run dev      # run the desktop app
npm run build    # make an installer in validflow-frontend/src-tauri/target/release/bundle
```

### Tests

```bash
npm test                                                    # lint, types and unit tests
cd validflow-frontend && npx playwright install chromium    # once
npm run test:e2e                                            # from the root: the whole app in a browser
```

Tests only touch files in temporary folders. CI runs the engine's tests on Windows, macOS and Linux, runs the packaged engine on real files there, and builds the desktop app on each.

### How it fits together

| Part | What it does |
| :-- | :-- |
| `validflow-backend/` | The engine, in Python: FastAPI, SQLite and watchdog. It watches folders and does all file work. |
| `validflow-frontend/src/` | The interface: React, TypeScript and Tailwind CSS. |
| `validflow-frontend/src-tauri/` | The desktop shell, in Rust with Tauri. It starts the engine, holds the tray icon and stops the engine when it quits. |

The engine only listens on your own computer, and only answers requests carrying a secret that the shell makes up at each start.

What was planned, what was left out and why is in the [roadmap](docs/ROADMAP.md).

## Contributing

Create a branch, use [Conventional Commits](https://www.conventionalcommits.org), and open a pull request. Pushing a `v*.*.*` tag builds and publishes a release, so only maintainers should do that.

## Licence

[ISC](LICENSE). Made by Ibe Precious: [GitHub](https://github.com/thevalidcode), [LinkedIn](https://www.linkedin.com/thevalidcode), [Twitter](https://twitter.com/thevalidcode).

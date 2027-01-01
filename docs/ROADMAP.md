# ValidFlow roadmap

Written January 2027, after reading and running v1.5.6 and looking at the tools people use instead.

## 1. What was wrong in v1.5.6

"Reproduced" means it was run and observed, not only read in the code.

### Breaks the product

| Problem | Evidence |
| :-- | :-- |
| **A fresh install could not start.** The database folder was never created, so the engine crashed with `unable to open database file`. | Reproduced |
| **Browser downloads were never sorted.** Browsers save to a temporary name and then rename. The watcher listened only for "created", so the finished file was ignored. | Reproduced with `a.pdf.crdownload` → `a.pdf` |
| **Undo did not exist.** The endpoint returned "undo not implemented yet", while the app advertised "One Click Undo". | `api/rules.py` |
| **Preview ignored the rules.** It listed everything in a folder, subfolders included, against one destination. | `api/rules.py` |
| No history of moves was kept, although the README said there was. Only errors were stored. | `models/` |

### Could lose files or expose the computer

| Problem | Evidence |
| :-- | :-- |
| **Any website could delete any file you own.** The local API had no authentication and allowed every origin, and `/rules/apply` deleted whatever path it was given. | Reproduced with a foreign `Origin` header |
| Deletes were permanent. | `os.remove` |
| The name-clash check and the move were separate steps, so a file appearing in between could be overwritten. | `move_file` |
| A large or slow download was processed after about 4 seconds even if still growing. | `_wait_for_stable` |
| A rule with no destination renamed a file onto itself, producing `a(1).pdf`. | `apply_rules` |
| With "stop on match" off, later rules ran against a path that no longer existed. | `apply_rules` |
| Stopping the engine ran `kill -9` on the first process `lsof` listed for port 4427, which could be ValidFlow's own window. | `backend.ts` |
| The window could write anywhere in the home folder, run shell commands, and had no content security policy. | `capabilities/default.json` |

### Smaller problems

- The rule form's Destination box showed the value from a different form.
- Failed requests were not shown; the screen just stayed as it was.
- No tests, CI, lock file for the frontend, or working lint (the config skipped TypeScript files).
- A log file was committed, and there was no `LICENSE`, although the README referred to one.
- The README said Poetry (the project used Pipenv), a `shared/` folder (absent), and automatic sorting by type (absent).

## 2. The alternatives

Many comparison pages are written by vendors of competing products, so treat them as claims. I did not install these tools, and I found little independent user feedback.

| Tool | Platform | Strengths | Limits | Sources |
| :-- | :-- | :-- | :-- | :-- |
| **Hazel 6** | macOS, $42 | Deep rules, text recognition, "Revert" and a pause action | Mac only | [FAQ](https://www.noodlesoft.com/?p=1852), [Heise](https://heise.de/-10000567) |
| **File Juggler** | Windows, paid | All/any conditions, file contents, several folders, searchable log | I found no mention of undo | [Features](https://filejuggler.com/features/), [Conditions](https://filejuggler.com/conditions) |
| **DropIt** | Windows, free | Portable, open source | Reported as unmaintained since 2018 | [Comparison](https://appmus.com/vs/hazel-vs-dropit), [vendor roundup](https://filearbor.com/blog/best-automatic-file-organizers-windows-mac) |
| **organize** | All, free | Simulation mode, duplicate filter, conflict options | Command line only | [Actions](https://organize.readthedocs.io/en/latest/actions/), [Filters](https://organize.readthedocs.io/en/v3.0.0/filters/) |
| **File Arbor** | Windows, macOS | Presets, several folders, offline | No Linux listing found | [AlternativeTo](https://alternativeto.net/software/file-arbor/about/) |
| **AI File Sorter, StratoSort** | Varies | Local models; changes wait for approval and can be reversed | Needs a model; a suggestion can be wrong | [AI File Sorter](https://www.promptquorum.com/power-local-llm/ai-file-sorter-review), [StratoSort](https://www.promptquorum.com/power-local-llm/stratosort-review) |

### What this says about expectations

- **Preview and undo are now normal.** Newer tools lead with them.
- **Unfinished downloads and loops are old sore points.** Hazel's manual tells people to [keep incomplete downloads elsewhere](https://www.noodlesoft.com/manual/hazel/attributes-actions/action-reference/), and its changelog records a [file-looping fix](https://mac.softpedia.com/progChangelog/Hazel-Changelog-22301.html).
- **People struggle to see why a rule did or didn't match** ([example](https://talk.macpowerusers.com/t/hazel-question-for-the-experts/)).
- **Deleting for good is discouraged.** organize's documentation [recommends the trash](https://organize.readthedocs.io/en/latest/actions/) for most uses.

ValidFlow's opening: a free, offline app for Windows, macOS **and** Linux with a visual rule builder, where every change can be previewed and undone.

## 3. Ranked features

| # | Feature | Why it ranks here |
| :-: | :-- | :-- |
| 1 | Activity history and undo, per file or per batch | Trust; previously advertised but missing |
| 2 | Preview using the real rule engine, with reasons for each match | Expected today; answers "why did it match?" |
| 3 | Several watched folders, and organising files already there | Basic in every paid rival |
| 4 | Rich conditions with all/any and groups: name, type, size, age, folder, website, contents | The core of a rules tool |
| 5 | Ordered actions: move, copy, rename, zip, bin, leave alone | The core of a rules tool |
| 6 | A bin that can always be undone, then hands over to the system recycle bin | No permanent deletes |
| 7 | Duplicate finder | Common need; safe with #6 |
| 8 | Large and old file clean-up | Common need; safe with #6 |
| 9 | Ready-made rules, import and export | Quick start, backup, sharing |
| 10 | Tray, pause, start at login, notifications, quiet hours | Needed for a background app |
| 11 | On-device suggestions | Most of the benefit of an "AI" organiser without a model, an account or an upload |
| 12 | Light and dark themes, keyboard access | Basic quality |

## 4. Left out for now

- **Tags.** macOS, Windows and Linux have no shared tag system, so a tag set here would be invisible in most file managers.
- **Text recognition for scans.** It needs a large extra engine. Text inside PDFs and Office files is supported.
- **Running scripts.** Powerful, but it turns an imported rule file into something that can run code.
- **Language models.** Large downloads, slower, and harder to explain than plain rules.
- **Code signing and automatic updates.** These need certificates and keys only the owner can obtain.

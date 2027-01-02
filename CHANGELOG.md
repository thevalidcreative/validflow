# Changelog

All notable changes to this project will be documented in this file. See [commit-and-tag-version](https://github.com/absolute-version/commit-and-tag-version) for commit guidelines.

## [2.0.0](https://github.com/thevalidcreative/validflow/compare/v1.5.6...v2.0.0) (2027-01-01)

Rebuilt around one promise: preview what happens to your files, and undo it afterwards.

### Upgrading from v1

* Your rules, watched folder and error history carry over. The old database is backed up first.
* "Delete" rules now put files in a bin you can undo from, instead of erasing them.
* If the app says an older ValidFlow is still running, restart your computer.
* The app isn't code-signed, so Windows and macOS warn you the first time. The README says what to do.
* So far the desktop window has only been tried by hand on Linux, and the tray menu and notifications haven't been tried by hand at all. Please report anything odd.

### Security

* Websites could use v1's local API to delete files. Only the app itself can use it now, so please update.

### Features

* Activity history, with undo for one file or a whole batch
* Live preview of what a rule matches, why, and where files would go
* Several watched folders, and organising files that are already there
* Conditions with and/or groups, including text inside files
* Steps in order: move, copy, rename, zip, bin or leave alone
* Duplicate finder, and clean-up for large and old files
* Ready-made and suggested rules, with import and export
* Tray, pause, quiet hours, start at login and notifications
* New interface with light and dark themes and keyboard shortcuts

### Bug Fixes

* Fresh installs no longer crash at the first start
* Browser downloads are sorted once they finish
* Files are never overwritten, even if the same name appears mid-move

### [1.5.6](https://github.com/thevalidcreative/validflow/compare/v1.5.5...v1.5.6) (2025-08-26)


### Bug Fixes

* updated api.ts ([fb12115](https://github.com/thevalidcreative/validflow/commit/fb121158d207710d6a9afb2861968256f77e3403))

### [1.5.5](https://github.com/thevalidcreative/validflow/compare/v1.5.4...v1.5.5) (2025-08-25)


### Bug Fixes

* integrate tauri-plugin-dialog for enhanced file dialog capabilities ([c3ec304](https://github.com/thevalidcreative/validflow/commit/c3ec304d1221c8a157bddfd7e40ed91064e90716))
* update error category type to use ErrorCategory enum in error_logs and rules ([4e5c6f0](https://github.com/thevalidcreative/validflow/commit/4e5c6f08f99245fa1993ed92310cad89d9a30196))

### [1.5.4](https://github.com/thevalidcreative/validflow/compare/v1.5.3...v1.5.4) (2025-08-24)


### Bug Fixes

* changed to tags instead of branches for releases ([4d8f902](https://github.com/thevalidcreative/validflow/commit/4d8f902b44d901c0cdeaeaf1441e4599a5e2b235))

### [1.5.3](https://github.com/thevalidcreative/validflow/compare/v1.5.2...v1.5.3) (2025-08-24)


### Bug Fixes

* updated build-app.yml ([ae9c22a](https://github.com/thevalidcreative/validflow/commit/ae9c22ab5c021d035b587f0f25fabd7244afd9ee))

### [1.5.2](https://github.com/thevalidcreative/validflow/compare/v1.5.0...v1.5.2) (2025-08-24)


### Bug Fixes

* made tauri version the same and updated the release script ([1ebaa04](https://github.com/thevalidcreative/validflow/commit/1ebaa04c9877ffe8eb70f47cc67fb19ea323fd4a))
* updated package.json ([3791389](https://github.com/thevalidcreative/validflow/commit/379138906f42b7ea6548dea3d7dd1b5286d2ad8f))
* updated package.json ([57ee210](https://github.com/thevalidcreative/validflow/commit/57ee210c4c2b8cde728aa6e29017bd6c5a244eca))

### [1.5.1](https://github.com/thevalidcreative/validflow/compare/v1.5.0...v1.5.1) (2025-08-24)


### Bug Fixes

* made tauri version the same and updated the release script ([1ebaa04](https://github.com/thevalidcreative/validflow/commit/1ebaa04c9877ffe8eb70f47cc67fb19ea323fd4a))

## [1.5.0](https://github.com/thevalidcreative/validflow/compare/v1.2.0...v1.5.0) (2025-08-24)


### Features

* Refactor Tauri application setup and integrate backend process management ([3c71964](https://github.com/thevalidcreative/validflow/commit/3c719649cf449c78cca654aa5f9ac2c181b1a32a))

## [1.4.0](https://github.com/thevalidcreative/validflow/compare/v1.2.0...v1.4.0) (2025-08-24)


### Features

* Refactor Tauri application setup and integrate backend process management ([3c71964](https://github.com/thevalidcreative/validflow/commit/3c719649cf449c78cca654aa5f9ac2c181b1a32a))

## [1.3.0](https://github.com/thevalidcreative/validflow/compare/v1.2.0...v1.3.0) (2025-08-24)


### Features

* Refactor Tauri application setup and integrate backend process management ([3c71964](https://github.com/thevalidcreative/validflow/commit/3c719649cf449c78cca654aa5f9ac2c181b1a32a))

## [1.3.0](https://github.com/thevalidcreative/validflow/compare/v1.2.0...v1.3.0) (2025-08-24)


### Features

* Refactor Tauri application setup and integrate backend process management ([3c71964](https://github.com/thevalidcreative/validflow/commit/3c719649cf449c78cca654aa5f9ac2c181b1a32a))

## [1.2.0](https://github.com/thevalidcreative/validflow/compare/v1.1.2...v1.2.0) (2025-07-22)


### Features

* update version syncing to include tauri.conf.json and enhance smart_move function with logging and retries ([88b77d1](https://github.com/thevalidcreative/validflow/commit/88b77d144fcc5ee27fc5191617004270ba3dbecd))

### [1.1.2](https://github.com/thevalidcreative/validflow/compare/v1.1.1...v1.1.2) (2025-07-22)

### [1.1.1](https://github.com/thevalidcreative/validflow/compare/v1.1.0...v1.1.1) (2025-07-22)


### Bug Fixes

* Update validflow icon. ([d5017dd](https://github.com/thevalidcreative/validflow/commit/d5017ddaa7166cbc050f32bc7299db869e8c7b22))

## [1.1.0](https://github.com/thevalidcreative/validflow/compare/v1.0.1...v1.1.0) (2025-07-22)


### Features

* Created an amazing UI for the desktop app, fixed the backend startup issue. ([8fe896a](https://github.com/thevalidcreative/validflow/commit/8fe896a80712dc9519bf48f510560e47bb4bdee0))

### 1.0.1 (2025-07-20)


### Bug Fixes

* cargo.toml ([1979ef2](https://github.com/thevalidcreative/validflow/commit/1979ef2a04dff8cd56c60b78ea2394792fd04fe8))
* correct libsoup package name in Linux dependencies ([c23b7db](https://github.com/thevalidcreative/validflow/commit/c23b7db139a580f869fa8d980ee7438faec4ba87))
* correct tray icon feature in Tauri dependency and refactor system tray implementation ([1779e33](https://github.com/thevalidcreative/validflow/commit/1779e33ab05a763fe29aae40af793f85a9a7a06f))
* Fixed workflow ([c6a7fbf](https://github.com/thevalidcreative/validflow/commit/c6a7fbf610c962389c9255beb507c7338172fa14))
* linux dependency ([6561888](https://github.com/thevalidcreative/validflow/commit/656188841c223af2347dbde81d13e2496251b747))
* remove Ubuntu from CI workflow matrix and delete Linux dependencies installation step ([e3b5cec](https://github.com/thevalidcreative/validflow/commit/e3b5cecf0457f2ccb660555cf5e5fece721b7cb1))
* revert version number to 1.0.0 in package.json ([e3a56c0](https://github.com/thevalidcreative/validflow/commit/e3a56c02555cb753ce10cbbf3e6cbc0953451d0e))
* update app identifier and clean up icon references in tauri configuration ([9dc8f7b](https://github.com/thevalidcreative/validflow/commit/9dc8f7bca4dae790c0770ebbeec975de8436b188))
* update build configuration and paths for external binaries in Tauri setup ([bfc13d0](https://github.com/thevalidcreative/validflow/commit/bfc13d01b2b1e26c862342fd166c7a1ee40aba1d))
* update CI workflow to include Ubuntu, add platform-specific dependencies, and refactor main application structure ([3bbc374](https://github.com/thevalidcreative/validflow/commit/3bbc374b1c58a25ff5aafd527ed27693250a3820))
* update Linux dependencies and change trigger to main branch ([1082937](https://github.com/thevalidcreative/validflow/commit/1082937dfebd4459bd9ba9a77ecf14b04be7fb79))
* updated build for mac ([de5ae95](https://github.com/thevalidcreative/validflow/commit/de5ae952e8df37d2bc4159a9e835a306bd13f429))
* updated linux dependency ([a66a3f8](https://github.com/thevalidcreative/validflow/commit/a66a3f89e82e7f50a2f6cc57e49676fcb1d08227))
* updated workflow. ([a50caef](https://github.com/thevalidcreative/validflow/commit/a50caef24edd66c9856c887ff8546453de3a96b3))

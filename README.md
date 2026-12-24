# Slashtype for Flow Launcher

Search and expand `/keyword` text snippets directly from [Flow Launcher](https://www.flowlauncher.com/) on Windows — works offline out of the box with up to 20 local snippets, and optionally syncs one library across Windows, macOS, browsers, email, and code editors.

## Features

- **Instant snippet lookup (`st`):** Type `st` followed by a `/keyword`, name, or phrase to filter your library and press Enter to expand placeholders (`{date}`, `{time}`, `{datetime}`, `{clipboard}`) straight to your clipboard.
- **Works offline with zero dependencies:** Pure Python standard library (`python -S` compatible). Ships with 8 starter snippets and supports up to 20 offline snippets locally.
- **Quick add from Flow Launcher:** Type `st add /sig Best regards, Alex` to save a new snippet right from the launcher.
- **Optional cloud sync:** Type `st connect` (or visit [slashtype.co/app/keys?app=flowlauncher](https://slashtype.co/app/keys?app=flowlauncher)) to generate a scoped read-and-add app key, then paste it into **Flow Launcher Settings → Plugins → Slashtype**.

## Install

- **From Flow Launcher Plugin Store:** Open Flow Launcher and run `pm install Slashtype` (once listed).
- **Manual / zip install:** Download `Slashtype.zip` from [GitHub Releases](https://github.com/founden-bot/slashtype-flow-launcher/releases/latest) or [slashtype.co/flow-launcher](https://slashtype.co/flow-launcher), or run `pm install https://github.com/founden-bot/slashtype-flow-launcher/releases/latest/download/Slashtype.zip`.

## Privacy

- Zero network requests until you explicitly paste a Slashtype app key in Plugin Settings.
- Reads the clipboard only when expanding a snippet that contains `{clipboard}`.
- Communicates only with `https://slashtype.co/api/v1/snippets` using your revocable scoped app key.

# Household Bills

A tiny, self-contained recurring bill schedule running in Docker behind **Nginx Proxy Manager (NPM)** on your home network (`bills.doggypound.net`).

- Shows each recurring bill, when it's paid (`monthly`, `quarterly`, `semi_annual`, `annual`), from what source, whether it is **Triggered by bill arriving**, and delivery method (**Paper mail** / **Email**).
- No checkboxes to mark bills paid, no dollar amounts, no passwords, and no overdue clutter.
- Pre-seeded payment sources:
  - `Checking`
  - `Chase Sapphire Reserve`
  - `Verizon Visa Card (Synchrony)`
  - `Auto-Pay`
  - `Manually in Quicken`
- All sources and bills are editable directly in the UI.
- Uses a single SQLite file at `./data/bills.db`.

## Deploy / Update in Arcane

1. In **Arcane**, open **Projects → `bill-tracker`** and use the `compose.yaml` (same contents as `docker-compose.yml` in this repo).
2. In **Nginx Proxy Manager**, point `bills.doggypound.net` → `http://192.168.86.124:8088` with a LAN-only Access List.
3. For updates after pushing changes to GitHub, pull and rebuild over SSH (Arcane's **Redeploy** button does **not** run `git pull` or pass `--build` for locally built stacks).

## Source Control & Backups (Git / GitHub)

This project is linked to the public GitHub repository:

- **Repository:** https://github.com/bfish2/bill-tracker
- **Branch:** `main` (tracking `origin/main`)
- **Arcane Stack Folder:** `/opt/docker/bill-tracker` on `192.168.86.124`
- **Host Port:** `8088` (`8088:8080` in `docker-compose.yml`)
- **Database Bind Mount:** `./data:/app/data` (`/opt/docker/bill-tracker/data/bills.db` on the host)

### Local PC → GitHub

```powershell
git add .
git commit -m "Describe your change"
git push
```

### Pull & Rebuild on Docker Host

```powershell
ssh root@192.168.86.124 "cd /opt/docker/bill-tracker && git pull && docker compose up -d --build"
```

Then hard-refresh your browser (`Ctrl + F5`).

> **Note:** Local databases (`*.db`, `data/`) and `.env` files are excluded by `.gitignore` and `.dockerignore`, so `git pull` will not overwrite your live bills database. See [RUNBOOK.md](RUNBOOK.md) for the full one-time setup and troubleshooting guide.
>
> **OneDrive note:** Because this folder is inside OneDrive, avoid editing the repository from multiple PCs at the same time to prevent sync conflicts inside `.git`.

## Backups

Copy `/opt/docker/bill-tracker/data/bills.db` periodically (e.g. with a simple host cron job).

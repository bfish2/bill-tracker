# Household Bills

A tiny, self-contained recurring bill schedule running in Docker behind **Nginx Proxy Manager (NPM)** on your home network (`bills.doggypound.net`).

- Shows each recurring bill, when it's paid (`monthly`, `quarterly`, `semi_annual`, `annual`), from what source, and whether it is **Triggered by bill arriving**.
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

1. **Copy the app files** into `/opt/docker/bill-tracker/` (leaving your existing `data/` folder intact so your bills are preserved).
2. In **Arcane**, open **Projects → `bill-tracker`** and click **Build & Deploy** (or **Redeploy** after rebuilding).
3. In **Nginx Proxy Manager**, point `bills.doggypound.net` → `http://<docker-vm-IP>:8088` with a LAN-only Access List.

## Backups

Copy `/opt/docker/bill-tracker/data/bills.db` periodically (e.g. with a simple host cron job).

# Household Bills

A tiny, self-contained recurring bill schedule designed to sit behind **Nginx Proxy Manager (NPM)** on your home network.

- Shows each recurring bill, when it's paid (`monthly`, `quarterly`, `semi_annual`, `annual`), and from what source.
- No checkboxes, no dollar amounts, no passwords, and no overdue clutter.
- Pre-seeded payment sources:
  - `Checking`
  - `Chase Sapphire Reserve`
  - `Verizon Visa Card (Synchrony)`
  - `Auto-Pay`
  - `Manually in Quicken`
- All sources and bills are editable directly in the UI.
- Uses a single SQLite file at `./data/bills.db`.
- Works with Apple **Private Wi-Fi Address** (rotating IPs) via a **one-time device pairing link** that sets a 5-year `HttpOnly` cookie.

## Deploy in Arcane

Arcane detects Compose projects with a `build:` directive automatically and shows a **Build & Deploy** button.

1. **Put the folder in Arcane's projects directory** on your Docker server (e.g., `/opt/docker/bill-tracker/`):
   - Either copy the `bill-tracker` folder directly into your Arcane projects folder, **or** push it to a private Git repo and use **Sync with Git** in Arcane.
2. **Open Projects → `bill-tracker`** in Arcane.
3. **Add `.env` in Arcane** (click **Add `.env` file**):
   ```env
   PAIR_TOKEN=<output of: openssl rand -hex 24>
   NPM_NETWORK_NAME=<your NPM Docker network name>
   TZ=America/Los_Angeles
   ```
   *(Check your NPM network name in Arcane under **Networks**, or with `docker network ls`.)*
4. **Click `Build & Deploy`**.
5. **Add a Proxy Host in Nginx Proxy Manager:**
   - **Domain Names:** e.g. `bills.home` (or your local domain)
   - **Scheme:** `http`
   - **Forward Hostname / IP:** `bill-tracker`
   - **Forward Port:** `8080`
   - **Access List:** Select a LAN-only Access List (e.g., `allow 192.168.1.0/24; deny all;`) so it stays off the public internet.
   - HTTPS is auto-detected from NPM's `X-Forwarded-Proto` header, so the pairing cookie works over either HTTP or HTTPS.
6. **Pair each device (once):**
   Open `https://<your-bills-domain>/pair/<PAIR_TOKEN>` (or `http://...`) once on each of your phones, PCs, and tablet. It redirects straight to the schedule and stores a 5-year cookie—no login screen afterwards. Any unpaired device gets a `403`.

## Tips

- **Add to Home Screen (iPhone/iPad):** After pairing in Safari, tap Share → *Add to Home Screen* for one-tap access.
- **Revoke all devices:** Change `PAIR_TOKEN` in `.env` and run `docker compose up -d`.
- **Backups:** Copy `./data/bills.db` periodically (e.g. with a simple host cron job).

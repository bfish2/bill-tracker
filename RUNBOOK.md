# Deployment & GitHub Workflow Runbook

This runbook documents the repeatable workflow used for **Household Bills** (`bfish2/bill-tracker`) on `192.168.86.124` with **Arcane**, **Docker Compose**, and **Nginx Proxy Manager**.

## 1. Current Setup Summary

| Item | Value |
| --- | --- |
| **GitHub Repo** | https://github.com/bfish2/bill-tracker (public, branch `main`) |
| **Local PC Path** | `C:\Users\betro\OneDrive\Documents\Technical\Antigravity_Projects\Bill_Tracker` |
| **Docker Host** | `root@192.168.86.124` |
| **Arcane Stack Folder** | `/opt/docker/bill-tracker` |
| **Host Port** | `8088` → container `8080` |
| **Database Path** | `/opt/docker/bill-tracker/data/bills.db` (bind-mounted via `./data:/app/data`) |
| **LAN URL (NPM)** | `https://bills.doggypound.net` → `http://192.168.86.124:8088` |

## 2. Routine Updates (After Pushing Changes to GitHub)

Run this single command from PowerShell:

```powershell
ssh root@192.168.86.124 "cd /opt/docker/bill-tracker && git pull && docker compose up -d --build"
```

Then hard-refresh your browser (`Ctrl + F5` on desktop).

### Important Arcane Gotcha
- **Do not rely on Arcane's *Redeploy* button alone** for locally built (`build: .`) stacks.
- Arcane's **Redeploy** dialog (*"Pull latest images for this redeploy"*) only pulls prebuilt images from a registry (Docker Hub / GHCR) and does **not** run `git pull` or pass `--build`.
- Running `git pull && docker compose up -d --build` over SSH both fetches the latest code and rebuilds the container image.

## 3. One-Time Setup on the Docker Host

Because Arcane runs inside a container that mounts `/opt/docker`, keep the Git repo directly inside `/opt/docker/bill-tracker`. Since `bfish2/bill-tracker` is **public**, no deploy key is required.

1. If `/opt/docker/bill-tracker` does **not** exist yet on the Docker host, clone it directly:
   ```powershell
   ssh root@192.168.86.124 "cd /opt/docker && git clone https://github.com/bfish2/bill-tracker.git bill-tracker"
   ```
   If `/opt/docker/bill-tracker` **already exists** (for example, with an existing `data/bills.db` folder), initialize Git in place so your live `data/` folder is untouched:
   ```powershell
   ssh root@192.168.86.124 "cd /opt/docker/bill-tracker && git init -b main && git remote add origin https://github.com/bfish2/bill-tracker.git && git fetch origin && git checkout -B main origin/main"
   ```
2. In **Arcane**, open **Projects → `bill-tracker`** and make sure `compose.yaml` matches `docker-compose.yml` in the repo (`build: context: .`, port `8088:8080`, volume `./data:/app/data`).
3. Build and start the stack:
   ```powershell
   ssh root@192.168.86.124 "cd /opt/docker/bill-tracker && docker compose up -d --build"
   ```
4. In **Nginx Proxy Manager**, confirm `bills.doggypound.net` points to `http://192.168.86.124:8088` with your LAN-only Access List.

## 4. Quick Troubleshooting

| Symptom | Likely Cause | Check / Fix |
| --- | --- | --- |
| **502 Bad Gateway** | Container stopped or port collision | `ssh root@192.168.86.124 "docker ps -a --filter name=bill-tracker && docker logs --tail 40 bill-tracker"` |
| **Port already allocated** | Another container owns port `8088` | `ssh root@192.168.86.124 "docker ps --format '{{.Names}}\t{{.Ports}}'"` and change the host port in `compose.yaml` and NPM |
| **UI changes didn't show up** | Reused old image or browser cache | Run `git pull && docker compose up -d --build`, then hard-refresh (`Ctrl + F5`) |
| **Build context not found in Arcane** | `build:` points outside `/opt/docker` | Keep the repo inside `/opt/docker/bill-tracker` and use `build: .` |
| **Bills look empty / reset** | Wrong `data/` folder mounted | Verify `/opt/docker/bill-tracker/data/bills.db` exists and `compose.yaml` mounts `./data:/app/data` |

## 5. Useful Checks

Verify code inside the stack folder and container status:

```powershell
ssh root@192.168.86.124 "cd /opt/docker/bill-tracker && git log -n 3 --oneline && docker compose ps"
```

Verify available ports on the Docker host:

```powershell
ssh root@192.168.86.124 "docker ps --format '{{.Names}}\t{{.Ports}}'"
```

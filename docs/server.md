# Nabd server (AWS EC2)

Where the app runs for the demo. It's an Ubuntu VM on AWS, paid for with the team's AWS credits ($100).
We only need it until the project discussion on **15 Dec 2026**. After that we delete it (see [Shut it down](#shut-it-down-after-15-dec)).

> **No secrets in this file.** No passwords, no `.pem` keys, no AWS access keys. Keys are shared privately, never through Git.

## Server details

| What            | Value                                |
| --------------- | ------------------------------------ |
| Public IP       | `16.170.130.161` (Elastic IP, does not change) |
| Region          | `eu-north-1` (Stockholm)             |
| Instance type   | `m7i-flex.large` (2 vCPU, 8 GB RAM, 30 GB gp3 disk, 2 GB swap) |
| OS              | Ubuntu Server 24.04 LTS              |
| Login user      | `ubuntu`                             |
| Owner (AWS)     | Abdelmanem                           |
| Test page       | http://16.170.130.161                |

## How teammates log in

Everyone uses **their own SSH key**. We don't pass the AWS `.pem` file around.

1. Make a key on your laptop (once):

   ```bash
   ssh-keygen -t ed25519 -C "your-name-nabd"
   ```

2. Send the **public** key (`~/.ssh/id_ed25519.pub`, one line starting with `ssh-ed25519`) to the server owner.
   Never send the file without `.pub`.
3. The owner adds it on the server:

   ```bash
   echo 'ssh-ed25519 AAAA... teammate-name' >> ~/.ssh/authorized_keys
   ```

4. Log in:

   ```bash
   ssh ubuntu@16.170.130.161
   ```

To remove someone, delete their line from `~/.ssh/authorized_keys`.

## How the server was built

Done once by the AWS account owner. Kept here so we can rebuild it if needed.

### 1. Budget alert (do this first)

Billing and Cost Management → **Budgets** → Create budget → *Use a template* → **Monthly cost budget**, amount `$40`, your email.
You get an email at 85% and 100% of the budget. Also check **Billing → Credits** every few days.

### 2. Launch the instance

EC2 → pick a region close to the team (top right) → **Launch instance**:

| Setting         | Value |
| --------------- | ----- |
| Name            | `nabd-server` |
| AMI             | **Ubuntu Server 24.04 LTS**, 64-bit (x86) |
| Instance type   | **`m7i-flex.large`** (2 vCPU, 8 GB RAM). If your account is on the *Free plan* and it isn't offered, use `c7i-flex.large` (4 GB) or `t3.small` (2 GB). |
| Key pair        | Create new → `nabd-key`, ED25519, `.pem`. Save it somewhere safe, **outside the repo**. |
| Network         | Default VPC, *Auto-assign public IP*: enabled |
| Security group  | Create new `nabd-sg` with the rules below |
| Storage         | **30 GiB gp3** |

Security group `nabd-sg` inbound rules:

| Type  | Port | Source      | Why |
| ----- | ---- | ----------- | --- |
| SSH   | 22   | `0.0.0.0/0` | Team login. Only key-based login is allowed (Ubuntu on EC2 has password login turned off), so only people whose key is on the server can get in. |
| HTTP  | 80   | `0.0.0.0/0` | The web app |
| HTTPS | 443  | `0.0.0.0/0` | Only needed if we add HTTPS |

If you want to be stricter, set SSH source to *My IP* — but home IPs change, so teammates would need to be re-added often.

### 3. Give it a fixed IP

EC2 → **Elastic IPs** → Allocate → Actions → *Associate* with `nabd-server`.
Without this the IP changes every time the instance is stopped and started.

### 4. Install Docker

From your laptop (in the repo folder):

```bash
chmod 400 ~/keys/nabd-key.pem                     # wherever you saved it
scp -i ~/keys/nabd-key.pem deploy/setup_server.sh ubuntu@<server-ip>:~
ssh -i ~/keys/nabd-key.pem ubuntu@<server-ip>
bash setup_server.sh
```

[`deploy/setup_server.sh`](../deploy/setup_server.sh) installs Docker + Docker Compose, adds 2 GB swap, runs `hello-world`, and starts a test page on port 80.

### 5. Check it works (the "done" test)

- `docker run hello-world` works on the server (log out and in again first so you don't need `sudo`).
- Open `http://<server-ip>` from your phone (on mobile data, not the same Wi-Fi). You should see **"Nabd server is up"**.

> **Seeing a `tedata.net` page instead?** Some home internet providers (e.g. TE Data / WE) intercept plain `http://` traffic and show their own notice page. The server is fine. Try mobile data or another network. HTTPS on port 443 avoids this once we set it up.

## Costs

Rough numbers for ~10 days running 24/7 (prices vary a bit by region):

| Item                         | ~Cost |
| ---------------------------- | ----- |
| `m7i-flex.large`             | ~$25  |
| 30 GB gp3 disk               | ~$1   |
| Public IPv4 / Elastic IP     | ~$1.5 |
| **Total**                    | **~$28 of the $100** |

Stopping the instance when nobody's using it saves the instance cost (disk and IP are still charged, but they're small).

## Shut it down after 15 Dec

1. EC2 → Instances → `nabd-server` → **Terminate**. This also deletes its disk.
2. EC2 → Elastic IPs → **Release** the address (it costs money while not attached).
3. EC2 → Volumes and Snapshots: delete anything left over.
4. Billing → check nothing is still charging.

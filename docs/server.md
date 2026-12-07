# Project server (AWS EC2)

Where the **Recommendation & Cloud project** runs for the demo: an Ubuntu virtual machine on AWS EC2, paid for with the AWS account's $100 credits.
We only need it until the project discussion on **15 Dec 2026**. After that we delete it (see [Shut it down](#shut-it-down-after-15-dec)).

> **No secrets in this file.** No passwords, no `.pem` keys, no AWS access keys. Keys are shared privately, never through Git.

## Server details

| What            | Value |
| --------------- | ----- |
| Public IP       | `16.170.130.161` (Elastic IP, does not change) |
| Test page       | http://16.170.130.161 |
| Region          | `eu-north-1` (Stockholm) |
| Instance type   | `m7i-flex.large`: 2 vCPU, 8 GB RAM |
| Disk            | 30 GB gp3 SSD, plus 2 GB swap |
| OS              | Ubuntu Server 24.04 LTS |
| Software        | Docker Engine, Docker Compose v2 |
| Login user      | `ubuntu` |
| AWS account     | Abdelmanem |

## How to connect

### Option A: from WSL / Linux / macOS (what we use)

Put the AWS key at `~/.ssh/rec-cloud-key.pem` and lock it down (SSH refuses keys that other users can read):

```bash
cp "/mnt/c/Users/<you>/Downloads/Recommendation & Cloud project key.pem" ~/.ssh/rec-cloud-key.pem
chmod 600 ~/.ssh/rec-cloud-key.pem
```

Add this to `~/.ssh/config` so you don't have to type the IP and key every time:

```
Host rec-cloud
    HostName 16.170.130.161
    User ubuntu
    IdentityFile ~/.ssh/rec-cloud-key.pem
    IdentitiesOnly yes
    ServerAliveInterval 60
```

Then:

```bash
ssh rec-cloud                           # open a shell on the server
ssh rec-cloud 'docker ps'               # run one command
scp some_file.txt rec-cloud:~           # copy a file to the server
```

### Option B: from Windows PowerShell

Windows 10/11 has `ssh` built in. Use the same `config` block in `C:\Users\<you>\.ssh\config` (with `IdentityFile C:\Users\<you>\.ssh\rec-cloud-key.pem`), then `ssh rec-cloud`.
If it complains the key is "too open", remove other users from the file's permissions (right-click → Properties → Security → Advanced → disable inheritance, keep only yourself).

### Option C: from the browser

AWS console → EC2 → Instances → select the instance → **Connect** → *EC2 Instance Connect* → Connect. No key needed, handy in an emergency.

### Teammates

Everyone uses **their own SSH key**; we don't pass the AWS `.pem` around.

1. On your laptop (once): `ssh-keygen -t ed25519 -C "your-name"`
2. Send the **public** key (`~/.ssh/id_ed25519.pub`, one line starting with `ssh-ed25519`) to the server owner. Never send the file without `.pub`.
3. The owner adds it on the server:

   ```bash
   echo 'ssh-ed25519 AAAA... teammate-name' >> ~/.ssh/authorized_keys
   ```

4. You log in with `ssh ubuntu@16.170.130.161`.

To remove someone, delete their line from `~/.ssh/authorized_keys`.

## How the server was built (and why)

This is the part we're likely to be asked about in the discussion.

### The big picture

```
 phone / laptop ──HTTP :80──►  AWS Security Group  ──►  EC2 VM (Ubuntu 24.04)
 team laptop   ──SSH  :22──►   (cloud firewall)          └─ Docker Engine
                                                            └─ container: nginx (test page)
                                                            └─ later: api, frontend, recommender
```

- **EC2** = a virtual machine we rent by the hour (Infrastructure as a Service, IaaS). We control the OS; AWS controls the hardware.
- **Docker** packages each part of the app (API, frontend, recommender) with its dependencies, so it runs the same on our laptops and on the server.
- **Docker Compose** starts all the containers together from one file (`docker compose up`).

### Step by step

| # | Step | Where | Why |
|---|------|-------|-----|
| 1 | **Budget alert** ($40/month, email) | AWS Billing → Budgets | We're on $100 credit. An alert warns us before anything costs real money. |
| 2 | **Region `eu-north-1`** | Console, top right | Each region is a separate data-centre group. Pick one and keep everything there. |
| 3 | **Ubuntu 24.04 LTS image (AMI)** | Launch instance | LTS = long-term support with security updates. The version Docker documents first. |
| 4 | **`m7i-flex.large`** (2 vCPU, 8 GB) | Launch instance | Recommender models (similarity matrices, embeddings) need RAM. 8 GB is comfortable, and this type is allowed on the AWS Free plan. |
| 5 | **Key pair (ED25519, `.pem`)** | Launch instance | Login uses public-key cryptography, not passwords. AWS puts the public key on the server; only whoever holds the private `.pem` can log in. |
| 6 | **Security group**: inbound 22, 80, 443 | Launch instance | AWS's firewall, in front of the VM. Everything not listed is blocked. 80/443 are open to everyone (it's a website). 22 is open too, but password login is disabled on EC2's Ubuntu, so only key holders get in. |
| 7 | **30 GB gp3 disk** | Launch instance | The default 8 GB is too small for the dataset (~1.6 GB: a 229 MB ratings CSV and a 1.4 GB metadata JSONL), Docker images, and the models we build from it. |
| 8 | **Elastic IP** `16.170.130.161` | EC2 → Elastic IPs | A normal public IP changes every stop/start. An Elastic IP is fixed, so the address we give people keeps working. |
| 9 | **Run [`deploy/setup_server.sh`](../deploy/setup_server.sh)** | On the server via SSH | Installs everything in a repeatable way (see below). |

### What the setup script does

Run from a laptop: `scp deploy/setup_server.sh rec-cloud:~` then `ssh rec-cloud 'bash setup_server.sh'`.

1. **`apt-get update && upgrade`**: installs security fixes the cloud image was missing.
2. **2 GB swap file**: overflow memory on disk. If the model briefly needs more than 8 GB, it slows down instead of being killed.
3. **Docker from Docker's official apt repository**: newer than Ubuntu's own `docker.io` package and includes the `docker compose` plugin. A GPG key lets `apt` check the packages are genuine.
4. **`systemctl enable --now docker`**: start Docker now and on every boot.
5. **Add `ubuntu` to the `docker` group**: run `docker` without `sudo`.
6. **`docker run hello-world`**: proves Docker can pull and run an image.
7. **Test page**: an `nginx` container (`rec-cloud-test`) on port 80 with `--restart unless-stopped`, so it comes back after a reboot.

The script is **idempotent**: each step checks first, so running it twice is safe (we did, and it was).

### How we verified it ("done" criteria from NBD-36)

| Check | Result |
|-------|--------|
| Log in to the server | `ssh rec-cloud` works |
| `docker run hello-world` | prints "Hello from Docker!", no `sudo` needed |
| Open a test page from another device | http://16.170.130.161 opened on a phone over mobile data |

> **Seeing a `tedata.net` page instead of ours?** Some home internet providers (e.g. TE Data / WE) intercept plain `http://` traffic and show their own notice page. Our server never even gets the request. Try mobile data or another network. HTTPS on port 443 avoids this once we set it up.

## Costs

Rough numbers for ~9 days running 24/7 in `eu-north-1`:

| Item                         | ~Cost |
| ---------------------------- | ----- |
| `m7i-flex.large`             | ~$20  |
| 30 GB gp3 disk               | ~$1   |
| Public IPv4 / Elastic IP     | ~$1   |
| **Total**                    | **~$22 of the $100** |

Stopping the instance when nobody is using it saves the instance cost (disk and IP are still charged, but they're small). The Elastic IP keeps the same address after a restart.

## Shut it down after 15 Dec

1. EC2 → Instances → select the instance → **Terminate**. This also deletes its disk.
2. EC2 → Elastic IPs → **Release** the address (it costs money while not attached).
3. EC2 → Volumes and Snapshots: delete anything left over.
4. Billing → check nothing is still charging.

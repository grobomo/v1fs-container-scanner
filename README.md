# V1FS Containerized Scanner

A production-ready container that wraps the Trend Micro **Vision One File
Security** (V1FS) Python SDK (`visionone-filesecurity`) so you can scan
individual files or entire directories from any Docker host. Ships with an
EICAR smoke-test so first-run validation is a single command.

## Contents

| File                 | Purpose                                           |
| -------------------- | ------------------------------------------------- |
| `Dockerfile`         | Builds a slim Python 3.11 image with the SDK.     |
| `scanner.py`         | CLI entrypoint that talks to `amaas.grpc`.        |
| `docker-compose.yml` | One-shot deployment with env-file wiring.         |
| `scan.sh`            | Host-side wrapper that mounts files into the container. |
| `.env.example`       | Template for required credentials.                |
| `requirements.txt`   | Pinned Python dependencies.                       |

## Prerequisites

- A Trend Micro **Vision One** tenant with the File Security app enabled.
- An API key with the `File Security scan` role.
- The region slug your tenant is homed in (e.g. `us-east-1`, `eu-central-1`,
  `ap-southeast-2`).
- Docker 24+ with the Compose plugin.

## Quick start (local)

```bash
git clone <this-repo> v1fs-container-scanner
cd v1fs-container-scanner

cp .env.example .env
$EDITOR .env          # set V1_API_KEY and V1_REGION

./scan.sh             # scans an auto-generated EICAR test file
```

You should see an `amaas.grpc` scan response JSON on stdout with a verdict
indicating the EICAR signature was detected. If that works, your credentials
and region are correct.

### Scan a real file

```bash
./scan.sh /var/tmp/suspicious.bin
```

### Scan a directory (recursive)

```bash
./scan.sh /var/tmp/incoming/
```

### Call the container directly

```bash
docker compose run --rm \
    -v /var/tmp/incoming:/scan-target:ro \
    v1fs-scanner /scan-target
```

## Deploying on AWS EC2

These steps assume Amazon Linux 2023 or Ubuntu 22.04 on a `t3.small` or larger
instance (the SDK uses gRPC/TLS; ~512 MB RAM is plenty for a single scanner).

### 1. Launch the instance

- **AMI:** Amazon Linux 2023 or Ubuntu 22.04 LTS.
- **Instance type:** `t3.small` (2 vCPU / 2 GB).
- **Security group:** allow **outbound 443/tcp** to the V1FS regional
  endpoint. No inbound rules are required — the scanner is a client.
- **IAM role (optional):** attach an instance profile that can pull the image
  from ECR if you publish one.

### 2. Install Docker

**Amazon Linux 2023:**

```bash
sudo dnf install -y docker git
sudo systemctl enable --now docker
sudo usermod -aG docker ec2-user
# log out/in so the group change takes effect
```

**Ubuntu 22.04:**

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-plugin git
sudo systemctl enable --now docker
sudo usermod -aG docker ubuntu
```

### 3. Get the code onto the host

```bash
git clone <this-repo> ~/v1fs-container-scanner
cd ~/v1fs-container-scanner
```

### 4. Provide credentials securely

Do **not** bake the API key into the image. Choose one of:

- **Env file (simplest):** `cp .env.example .env && chmod 600 .env` and fill
  it in. Compose reads it automatically.
- **AWS SSM Parameter Store (recommended):**

  ```bash
  aws ssm put-parameter --name /v1fs/api-key --type SecureString --value '...'
  aws ssm put-parameter --name /v1fs/region  --type String       --value us-east-1

  export V1_API_KEY="$(aws ssm get-parameter --name /v1fs/api-key --with-decryption --query Parameter.Value --output text)"
  export V1_REGION="$(aws ssm get-parameter  --name /v1fs/region  --query Parameter.Value --output text)"
  ```

  Then create `.env` from those variables, or pass `-e V1_API_KEY -e V1_REGION`
  to `docker compose run`.

### 5. Build and smoke-test

```bash
docker compose build
./scan.sh          # EICAR round-trip
```

### 6. Schedule recurring scans (optional)

For periodic directory scans, drop a cron entry. Example — scan
`/var/log/inbound` every 15 minutes and append JSON output to a log:

```cron
*/15 * * * * cd /home/ec2-user/v1fs-container-scanner && ./scan.sh /var/log/inbound >> /var/log/v1fs-scan.log 2>&1
```

## Configuration reference

| Variable         | Required | Description                                          |
| ---------------- | :------: | ---------------------------------------------------- |
| `V1_API_KEY`     |   yes    | Vision One API key.                                  |
| `V1_REGION`      |   yes    | Regional slug, e.g. `us-east-1`.                     |
| `V1_EICAR_PATH`  |    no    | Where to write the EICAR test file inside container. Default `/scan/eicar.com`. |

CLI flags mirror the env vars: `--api-key`, `--region`, `--eicar-path`,
plus `-v/--verbose` for debug logging.

## Output

- A **single** scan emits one JSON object.
- A **directory** scan emits a JSON array, one entry per file.
- Per-file errors are captured as `{"file": "...", "error": "..."}` and the
  process exits non-zero so you can detect partial failures.

## Troubleshooting

| Symptom                                    | Fix                                                                                     |
| ------------------------------------------ | --------------------------------------------------------------------------------------- |
| `Missing V1_API_KEY` on startup            | `.env` missing or not mounted. Check `docker compose config`.                           |
| `grpc._channel._InactiveRpcError` / UNAVAILABLE | EC2 security group is blocking outbound 443, or the region slug is wrong.          |
| `PERMISSION_DENIED`                        | API key lacks the File Security scan role.                                              |
| EICAR not detected                         | The SDK reached the service but returned `cleanInternalError` — check the raw response. |

## Security notes

- Mount scan targets **read-only** (`:ro`). The sample compose file already
  does this for the bundled `./scan` directory.
- The container runs as a non-root `scanner` user.
- Never commit `.env` — it is ignored via `.gitignore` / `.dockerignore`.

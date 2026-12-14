# TSM always-free self-hosted production deployment

This deployment runs the existing Node.js API in Docker Engine and Docker Compose, with Caddy providing automatic HTTPS. Evidence is persisted on the VM's mounted filesystem and encrypted backups are copied to Oracle Object Storage. All application/runtime components in this stack are open source: Ubuntu, Docker Engine/Compose, Node.js, Caddy, and age.

## Availability and cost boundary

The target is Oracle Cloud Infrastructure (OCI) Always Free Ampere A1 in the tenancy's home region. Oracle currently documents a combined allowance equivalent to 2 OCPUs and 12 GB RAM, 200 GB of block-volume storage, 20 GB of combined Object/Archive Storage for a Free account, and 10 TB monthly outbound transfer. Check the current tenancy limits before provisioning:

- https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier.htm
- https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm

**This is a best-effort free-tier host, not an uptime SLA.** Oracle may reclaim an Always Free compute instance when its seven-day utilization measurements remain below the published CPU, network, and (for A1) memory thresholds. Low-traffic workloads can therefore be reclaimed. Do not generate artificial load to evade reclamation. A guaranteed always-on service with contractual availability cannot be promised at $0 for arbitrary traffic.

Do not upgrade the tenancy, create paid resources, or accept overage billing as part of this deployment. Keep all resources marked Always Free and verify the tenancy's limits before applying changes.

## 1. Provision the free VM

In the OCI Console:

1. Use the tenancy's home region and create an Ubuntu 24.04 LTS ARM64 VM.
2. Select VM.Standard.A1.Flex and allocate no more than 2 OCPUs and 12 GB RAM across all A1 instances in the tenancy.
3. Keep the boot volume and any additional block volumes within the 200 GB Always Free block-volume allowance. A 50 GB boot volume is sufficient for this application and Docker images.
4. Assign a public IPv4 address. Do not create a paid load balancer.
5. Configure the VCN security list or Network Security Group to allow TCP 80/443 and UDP 443 from the internet. Restrict TCP 22 to the operator's trusted source IP range. The VM firewall also applies these ports.
6. Create a DNS A record for the API hostname and point it at the VM's public IPv4 address. The hostname must resolve publicly before Caddy can obtain its TLS certificate.

The app's static public frontend remains GitHub Pages. This VM hosts only the API and reverse proxy.

## 2. Bootstrap the host

Copy this repository to the VM or check it out, then run:

```bash
sudo bash deploy/oracle/bootstrap.sh
```

The script installs Docker Engine from Docker's official Ubuntu repository, Docker Compose, age, UFW, fail2ban, and unattended security upgrades. It creates persistent directories and installs the systemd backup timer. The SSH account must use public-key authentication; log out and back in after the script adds it to the Docker group.

## 3. Configure OIDC and the API

Create `/etc/tsm/production.env` with mode 0600. Never commit it to Git:

```bash
sudo install -m 0600 /dev/null /etc/tsm/production.env
sudoedit /etc/tsm/production.env
```

Required variables:

```dotenv
API_HOSTNAME=api.example.org
SOURCE_COMMIT=initial
OIDC_ISSUER=https://cognito-idp.us-east-2.amazonaws.com/us-east-2_R0UHUtltv
OIDC_AUDIENCE=tsm-console-api
OIDC_CLIENT_ID=7u78gpqe07f8b3l57q3icmqnlt
OIDC_CLIENT_SECRET=RETRIEVE_THE_EXISTING_CLIENT_SECRET_FROM_THE_IDENTITY_ADMIN
OIDC_REDIRECT_URI=https://api.example.org/api/auth/callback
OIDC_JWKS_URL=https://cognito-idp.us-east-2.amazonaws.com/us-east-2_R0UHUtltv/.well-known/jwks.json
OIDC_SCOPES=openid profile email tsm-console-api/access
TSM_SESSION_SECRET=GENERATE_A_UNIQUE_RANDOM_SECRET_AT_LEAST_32_CHARACTERS
TSM_API_READ_ONLY=1
```

Replace the hostname and secret values. Generate a session secret with `openssl rand -base64 48`. Set `OIDC_REDIRECT_URI` to the exact API hostname. In the Cognito app client, add that exact callback URL to the allowed callback URLs before moving browser traffic. Keep the existing operator/reviewer groups and administrator-controlled membership.

The Compose stack deliberately enforces:
- OIDC authentication; external identity provider bootstrap only.
- Exact CORS origin `https://atphobia22.github.io`.
- Secure, HttpOnly, SameSite=None browser cookies.
- HTTPS-only public ingress through Caddy.
- No direct public port for the Node API.
- `TSM_API_READ_ONLY=1` by default.
- A single API replica because the current evidence store is an atomic file-backed JSON store, not a multi-writer database.

## 4. Configure encrypted backups

Create an age keypair on a trusted offline operator machine and keep the private identity offline:

```bash
age-keygen -o tsm-backup-identity.txt
age-keygen -y tsm-backup-identity.txt
```

Use the printed `age1...` recipient in the host backup configuration. Do not copy the private identity to the server.

Create an OCI Object Storage bucket in the tenancy's home region, staying within the 20 GB Always Free allowance. Create a dynamic group that matches only this VM and an IAM policy scoped to that bucket, for example:

```text
Allow dynamic-group TSM-Production-Instances to manage objects in compartment <BACKUP_BUCKET_COMPARTMENT> where target.bucket.name = 'tsm-production-backups'
```

Use OCI instance-principal authentication; do not store OCI API private keys on the VM. Configure `/etc/tsm/backup.env` (mode 0600):

```dotenv
OCI_REGION=us-ashburn-1
OCI_BACKUP_BUCKET=tsm-production-backups
TSM_BACKUP_AGE_RECIPIENT=age1REPLACE_WITH_THE_OFFLINE_PUBLIC_RECIPIENT
TSM_EVIDENCE_HOST_DIR=/srv/tsm/evidence
TSM_BACKUP_RETENTION_DAYS=30
```

Set `OCI_REGION` to the actual home region. Install the OCI CLI using the official instructions and verify instance-principal access:

- https://docs.oracle.com/en-us/iaas/Content/API/SDKDocs/cliinstall.htm
- https://docs.oracle.com/en-us/iaas/Content/Identity/Tasks/callingservicesfrominstances.htm

The systemd timer runs a daily encrypted backup at 03:17 UTC once `/etc/tsm/backup.env` exists. The backup script validates a 7–365 day retention window (30 days by default) and prunes only objects matching its own timestamped backup naming convention after a successful upload. Check it with:

```bash
sudo systemctl list-timers tsm-backup.timer
sudo systemctl start tsm-backup.service
sudo journalctl -u tsm-backup.service --since today
```

Restore only with an offline-held age identity. A restore operation stops the API, verifies the encrypted archive checksum and evidence-store shape, installs the file atomically, and rolls back to the previous file if readiness fails. Test restore on a separate VM before enabling production writes.

## 5. Configure GitHub deployment

Add these repository Actions secrets after the VM and host key are ready:

- `ORACLE_SSH_HOST`: the VM public IP or DNS hostname.
- `ORACLE_SSH_USER`: the provisioned SSH user.
- `ORACLE_SSH_KEY`: a dedicated deployment private key.
- `ORACLE_SSH_KNOWN_HOSTS`: the host-key line obtained and verified through a trusted OCI console session.
- `ORACLE_API_URL`: the HTTPS API origin, for example `https://api.example.org`; this is used by the exact-build acceptance test.

After the first API deployment passes acceptance, set repository variable `TSM_API_BASE_URL` to the same HTTPS API origin so the Pages build uses this host. The deployment workflow refuses unpinned SSH host keys, syncs the exact main commit, builds the image on the VM, checks readiness, and runs the production API acceptance suite against the exact build SHA. It automatically restores the previous release if the external acceptance check fails.

The workflow skips deployment if its SSH secrets or API origin are not configured. It does not create a cloud account, provision an OCI VM, change Cognito callback settings, or change GitHub repository variables.

## 6. First deployment and acceptance

After configuring the host and GitHub secrets, run the **TSM Oracle Always-Free Deploy** workflow from the Actions tab or merge a main-branch change that touches the API/deployment paths. Verify:

- `GET https://api.example.org/ready` reports the exact deployed `build_sha`, `ready=true`, `auth_ready=true`, and `api_read_only=true`.
- OIDC discovery, PKCE login, secure cookies, credentialed CORS and preflight pass.
- Unauthenticated evidence mutation is rejected, and community, telemetry and syslog ingestion remain disabled while the API is read-only.
- The live USGS response contains New Harmony (03378500) and Mount Carmel (03377500), with source URIs and retrieval timestamps.
- The daily backup succeeds and an encrypted restore has been proven on a separate instance.

Only after the off-host backup and restore have been verified should an administrator deliberately set `TSM_API_READ_ONLY=0`. The current storage engine remains single-instance file-backed storage; this is not a claim of multi-node HA, database replication, or a contractual SLA.

## Rollback

The deployment workflow retains the previous release directory and switches the `/opt/tsm/current` symlink only after the new release is unpacked. If a deployment readiness or API acceptance check fails, restore the previous symlink and restart its Compose stack. Keep at least two known-good release directories until the new release has passed acceptance.

# Deploy AURORA 0.2 using only an Android phone

## Chosen target: Oracle Cloud Always Free
Use an Ubuntu VM marked **Always Free Eligible**. For J2ME reverse-engineering,
prefer Ampere A1 ARM with 2 OCPU / 12 GB RAM if available. Oracle may report
out-of-host-capacity in a region; this is a provider capacity issue, not an
AURORA error. Do not create resources that are not marked Always Free.

## What you need
- Android phone and browser
- Oracle Cloud account
- A valid payment card may be required by Oracle for identity verification
- A free DNS name (for example, a DuckDNS subdomain) so HTTPS can be issued
- The AURORA ZIP from this package

## High-level steps
1. Sign up at Oracle Cloud Free Tier and choose the home region carefully.
2. Create an Ubuntu VM and select an Always Free eligible shape. Use the minimum
   boot volume that comfortably fits the app and working files.
3. Create a public IP and network security rules:
   - Allow TCP 22 only from your own IP where practical.
   - Allow TCP 80 and 443 from the Internet.
   - Do NOT expose TCP 8765 publicly.
4. Open Oracle Cloud Shell in the browser. Use its upload control to upload
   `AURORA_0_2_J2ME.zip` from the phone if the mobile browser supports file upload.
   Alternatively, upload it to a private cloud drive and download it from the VM.
5. SSH from Cloud Shell to the VM using the SSH key created during VM setup.
6. On the VM, extract the archive to `/opt/aurora`:
   ```bash
   sudo mkdir -p /opt/aurora
   sudo unzip AURORA_0_2_J2ME.zip -d /tmp/aurora-package
   sudo cp -a /tmp/aurora-package/AURORA_0_2_J2ME/. /opt/aurora/
   ```
   If the ZIP has a different top-level folder, inspect with `unzip -l` and adjust.
7. Run:
   ```bash
   cd /opt/aurora
   sudo bash deploy/oci-ubuntu-setup.sh
   ```
8. Create a free DNS hostname and point its A record to the VM public IPv4 address.
   Configure the DNS provider's IP updater if the address can change.
9. Copy `deploy/nginx-aurora.conf.example` to `/etc/nginx/sites-available/aurora`,
   replace the example hostname, enable it, then issue a certificate:
   ```bash
   sudo cp /opt/aurora/deploy/nginx-aurora.conf.example /etc/nginx/sites-available/aurora
   sudo nano /etc/nginx/sites-available/aurora
   sudo ln -s /etc/nginx/sites-available/aurora /etc/nginx/sites-enabled/aurora
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot --nginx -d YOUR_HOSTNAME
   ```
   If no terminal editor is practical on Android, use a shell command with
   `sed` to replace the example hostname.
10. Retrieve the API token:
   ```bash
   sudo cat /etc/aurora/aurora.env
   ```
   Keep it private. Open `https://YOUR_HOSTNAME` on Android and enter the token.

## Data and backup
- Project files are stored in `/var/lib/aurora`.
- Back up this directory regularly to a separate private location.
- Never put API tokens or game files in a public Git repository.
- Check Oracle's current Always Free quotas and billing dashboard periodically.
- The AURORA job queue is in-memory; queued jobs are re-queued after service restart.
  A job actively running during a crash may need to be submitted again.

## Important status
This setup installs Python and Java runtime, but does NOT install/configure CFR,
a Java ME compiler/preverifier, or an emulator automatically. Those adapters
must be added and tested on the server before claiming full decompile/build/runtime
support. Current resource-only build and static JAR validation remain the available
baseline.

## Troubleshooting
```bash
sudo systemctl status aurora --no-pager
sudo journalctl -u aurora -n 100 --no-pager
sudo nginx -t
sudo systemctl status nginx --no-pager
```

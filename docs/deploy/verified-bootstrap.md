# Verified release bootstrap

Use the bootstrap supplied with the repository. It downloads the Pi bundle
for an explicit tag, or reads a local release copy, and verifies it against
a SHA-256 digest from a trusted release record. Confirm the digest through
the release process before using it.

```sh
bash scripts/bootstrap.sh --tag v1.7.0-rc.1 --sha256 "$GPS_TIME_BUNDLE_SHA256" \
  --profile hackergadgets-aio --bundle ./gps-time-pi-deploy.tar.gz --dry-run
```

The dry run verifies both the checksum and packaged release version and
generates sample hardware snippets in temporary storage. For installation
on a station with its receiver, PPS, gpsd and chrony already prepared,
omit `--dry-run` and specify a new `--profile-dir` to retain the snippets.
Omit `--bundle` to fetch a published release asset over HTTPS.

## Raspberry Pi image plan

Build from Raspberry Pi OS Lite with a maintained pi-gen revision. The
custom stage should install a verified GPS Time bundle and defer receiver,
PPS pin and credentials to first boot. Include only the core timing services.
Keep SDR, Web SDR, feeders, experimental modules and recording off. Run
a clean-image test in a separate disposable workspace and confirm the
first boot behavior on the supported Pi boards before releasing an image.

The image stage and first-boot integration are still pending.

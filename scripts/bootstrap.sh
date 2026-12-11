#!/usr/bin/env bash
# Verify a released Pi bundle before its installer can run.
set -euo pipefail

help() {
  cat <<'USAGE'
Usage: bash scripts/bootstrap.sh --tag VERSION --sha256 DIGEST --profile PROFILE
                                 [--bundle FILE] [--dry-run] [--profile-dir DIR]

Profiles: uputronics, adafruit-ultimate, waveshare-l76x, sparkfun-gnss-flex,
          hackergadgets-aio, usb-gps.
The expected SHA-256 must come from a trusted release record.
--bundle uses a local copy. --dry-run verifies and generates sample snippets
in a temporary directory without installing or writing the profile directory.
USAGE
}

tag= digest= profile= bundle= profile_dir= dry_run=0
while (($#)); do
  case "$1" in
    --tag|--sha256|--profile|--bundle|--profile-dir)
      if (($# < 2)); then help >&2; exit 2; fi
      case "$1" in
        --tag) tag=$2 ;;
        --sha256) digest=$2 ;;
        --profile) profile=$2 ;;
        --bundle) bundle=$2 ;;
        --profile-dir) profile_dir=$2 ;;
      esac
      shift 2 ;;
    --dry-run) dry_run=1; shift ;;
    --help|-h) help; exit 0 ;;
    *) help >&2; exit 2 ;;
  esac
done
if [[ ! "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9.-]+)?$ || ! "$digest" =~ ^[[:xdigit:]]{64}$ ]]; then
  help >&2
  exit 2
fi
if [[ -z "$profile" && -t 0 ]]; then
  printf 'Hardware profile (see --help): ' >&2
  read -r profile
fi
if [[ -z "$profile" ]]; then
  help >&2
  exit 2
fi

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
archive="$work/gps-time-pi-deploy.tar.gz"
if [[ -n "$bundle" ]]; then
  cp -- "$bundle" "$archive"
else
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    "https://github.com/nathansottung/gps-time/releases/download/$tag/gps-time-pi-deploy.tar.gz" \
    --output "$archive"
fi
printf '%s  %s\n' "${digest,,}" "$archive" | sha256sum --check --status || {
  echo 'Bundle SHA-256 did not match.' >&2
  exit 1
}
python3 -I - "$archive" "$work" <<'PY'
import sys
import tarfile
from pathlib import PurePosixPath

with tarfile.open(sys.argv[1], "r:gz") as archive:
    members = archive.getmembers()
    for entry in members:
        path = PurePosixPath(entry.name)
        if (not path.parts or path.parts[0] != "gps-time" or ".." in path.parts
                or not (entry.isfile() or entry.isdir())):
            raise SystemExit("Bundle contains an unexpected entry")
        entry.uid = entry.gid = 0
        entry.mode &= 0o755
    archive.extractall(sys.argv[2], members=members, filter="data")
PY
release="$work/gps-time"
[[ -f "$release/install.sh" ]] || { echo "Bundle has no station installer." >&2; exit 1; }
if [[ "$(cat "$release/gps_time_pi/VERSION")" != "${tag#v}" ]]; then
  echo 'Bundle version does not match the requested release.' >&2
  exit 1
fi
mkdir "$work/profile"
(cd "$work/profile" && python3 -I "$release/tools/generate_config.py" --profile "$profile")
if ((dry_run)); then
  printf 'Verified %s for %s. No installation performed.\n' "$tag" "$profile"
  exit 0
fi
if [[ -z "$profile_dir" ]]; then
  echo 'Set --profile-dir to a new directory for hardware configuration snippets.' >&2
  exit 2
fi
mkdir -- "$profile_dir"
cp -r -- "$work/profile/generated/." "$profile_dir/"
printf 'Review configuration snippets in %s. The station installer assumes the base timing configuration is ready.\n' "$profile_dir"
(
  cd "$release"
  if ((EUID == 0)); then
    bash install.sh
  else
    sudo bash install.sh
  fi
)

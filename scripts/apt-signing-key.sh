# Read the sole primary OpenPGP fingerprint from a downloaded APT key file.
# Subkeys remain associated with that primary. Reject bundles with multiple
# primaries so signed-by does not grant trust to additional keys.
apt_primary_fingerprint() {
  local records
  records=$(gpg --show-keys --with-colons "$1" 2>/dev/null) || return 1
  awk -F: '
    $1 == "pub" { count++; primary = 1; next }
    $1 == "fpr" && primary { fingerprint = $10; primary = 0 }
    END { if (count != 1 || fingerprint == "") exit 1; print fingerprint }
  ' <<< "$records"
}

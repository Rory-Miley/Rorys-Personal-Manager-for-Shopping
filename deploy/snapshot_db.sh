#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONTAINER_NAME="${RPM_SHOP_CONTAINER:-rpm-shoppin}"
CREATE_BACKUP=0

usage() {
  cat <<EOF
Usage: $(basename "$0") [--backup] [-h|--help]

Create a WAL-safe live snapshot of the SQLite database inside the running
RPM-Shoppin' Docker container (\${RPM_SHOP_CONTAINER:-rpm-shoppin}).

Options:
  --backup    Also save a timestamped UTC copy under /data/backups/
  -h, --help  Show this help message and exit
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backup)
      CREATE_BACKUP=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: 'docker' command not found in PATH." >&2
  exit 1
fi

if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  echo "Error: Container '${CONTAINER_NAME}' is not running." >&2
  echo "Start it first (or set RPM_SHOP_CONTAINER to the running container name)." >&2
  exit 1
fi

echo "Creating WAL-safe SQLite snapshot inside '${CONTAINER_NAME}'..."

docker exec -i "$CONTAINER_NAME" python3 - "$CREATE_BACKUP" <<'PY'
from datetime import datetime, timezone
import os
import shutil
import sqlite3
import sys

create_backup = sys.argv[1] == "1"
src_path = "/data/rpm_shop.db"
tmp_path = "/data/rpm_shop_snapshot.db.tmp"
dst_path = "/data/rpm_shop_snapshot.db"

if not os.path.exists(src_path):
    print(f"Error: Source database not found at {src_path}", file=sys.stderr)
    sys.exit(1)

if os.path.exists(tmp_path):
    os.remove(tmp_path)

src_conn = sqlite3.connect(src_path)
tmp_conn = sqlite3.connect(tmp_path)
try:
    src_conn.backup(tmp_conn)
finally:
    tmp_conn.close()
    src_conn.close()

check_conn = sqlite3.connect(tmp_path)
try:
    row = check_conn.execute("PRAGMA integrity_check").fetchone()
    result = row[0] if row else None
    if result != "ok":
        raise RuntimeError(f"PRAGMA integrity_check failed: {result!r}")
finally:
    check_conn.close()

os.replace(tmp_path, dst_path)
print(f"Verified snapshot at {dst_path} (integrity_check: ok)")

if create_backup:
    backups_dir = "/data/backups"
    os.makedirs(backups_dir, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(backups_dir, f"rpm_shop_{stamp}.db")
    shutil.copy2(dst_path, backup_path)
    print(f"Saved timestamped backup: {backup_path}")
PY

HOST_DATA_DIR="$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$CONTAINER_NAME" 2>/dev/null || true)"
if [[ -z "$HOST_DATA_DIR" ]]; then
  HOST_DATA_DIR="${REPO_ROOT}/data"
fi

HOST_SNAPSHOT_PATH="${HOST_DATA_DIR}/rpm_shop_snapshot.db"
SIZE_INFO=""
if [[ -r "$HOST_SNAPSHOT_PATH" ]]; then
  SIZE_HUMAN="$(ls -lh "$HOST_SNAPSHOT_PATH" | awk '{print $5}')"
  SIZE_INFO=" (${SIZE_HUMAN})"
fi

echo ""
echo "Snapshot ready on host: ${HOST_SNAPSHOT_PATH}${SIZE_INFO}"
echo ""
echo "1) Copy to your Mac (run on Mac):"
echo "   scp $(whoami)@<server-ip>:${HOST_SNAPSHOT_PATH} /tmp/rpm_shop_prod_copy.db"
echo ""
echo "2) Run local backend against the snapshot (run on Mac in repo root):"
echo "   RPM_SHOP_DB_PATH=/tmp/rpm_shop_prod_copy.db .venv/bin/uvicorn backend.main:app --reload --port 8000"

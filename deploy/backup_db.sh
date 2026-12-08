#!/usr/bin/env bash
# Sauvegarde quotidienne de la base PostgreSQL (carte #51).
# 1. pg_dump  : copie toute la base dans un fichier compressé
# 2. gpg      : chiffre ce fichier en AES-256 avec une phrase secrète
# 3. rclone   : envoie le fichier chiffré sur Cloudflare R2 (bucket privé)
# Lancé chaque nuit par cron sur le VPS. Les secrets sont dans /root/.backup.env, jamais dans Git.
set -euo pipefail

source /root/.backup.env

TIMESTAMP=$(date -u +%Y-%m-%d_%H%M)
OBJECT_NAME="footconnect_${TIMESTAMP}.dump.gpg"
TMP_FILE=$(mktemp)

# Supprime le fichier temporaire à la fin du script, même en cas d'erreur
trap 'rm -f "$TMP_FILE"' EXIT

pg_dump --format=custom "$DATABASE_URL" \
  | gpg --batch --yes --pinentry-mode loopback \
        --symmetric --cipher-algo AES256 \
        --passphrase-file "$PASSPHRASE_FILE" \
        --output "$TMP_FILE"

rclone copyto "$TMP_FILE" "r2:${R2_BUCKET}/${OBJECT_NAME}"

echo "$(date -u '+%F %T') Sauvegarde envoyée : ${OBJECT_NAME} ($(du -h "$TMP_FILE" | cut -f1))"

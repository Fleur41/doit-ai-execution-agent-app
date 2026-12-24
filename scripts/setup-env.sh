#!/bin/sh
# Create .env with freshly generated local secrets. Never overwrites an existing file.
set -eu
cd "$(dirname "$0")/.."
if [ -e .env ]; then echo ".env already exists, leaving it alone"; exit 0; fi
umask 077
sed -e "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=$(openssl rand -hex 32)|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(openssl rand -hex 16)|" .env.example > .env
echo "Created .env. Add your SARVAM_API_KEY to enable AI and voice."

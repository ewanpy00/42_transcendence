#!/bin/sh

set -eu

cd "$(dirname "$0")/.."

# Environment file setup
if [ ! -e .env ]; then
    cp .env.example .env
    echo "Created .env. Fill in the required settings before starting."
else
    echo "Keeping existing .env."
fi

# Setup secrets directory
umask 077

mkdir -p secrets
chmod 700 secrets

if [ ! -e secrets/postgres_password.txt ]; then
    openssl rand -hex 32 > secrets/postgres_password.txt
    echo "Created PostgreSQL password."
elif [ ! -s secrets/postgres_password.txt ]; then
    echo "Error: existing PostgreSQL password file is empty." >&2
    exit 1
else
    echo "Keeping existing PostgreSQL password."
fi

chmod 600 secrets/postgres_password.txt

# Setup Nginx SSL certificate and key
mkdir -p secrets/nginx
chmod 700 secrets/nginx

cert_file=secrets/nginx/localhost.crt
key_file=secrets/nginx/localhost.key

if [ -s "$cert_file" ] && [ -s "$key_file" ]; then
    echo "Keeping existing certificate and private key."
else
    if [ -e "$cert_file" ] || [ -e "$key_file" ]; then
        echo "Warning: incomplete or empty TLS pair; recreating both files." >&2
    fi

    openssl req -x509 -nodes -newkey rsa:2048 \
        -keyout "$key_file" \
        -out "$cert_file" \
        -days 365 \
        -subj "/CN=localhost" \
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"

    echo "Created localhost certificate and private key."
fi

chmod 600 "$key_file"
chmod 644 "$cert_file"

#!/bin/sh
# SECRET_KEY verilmemişse (veya örnek değerse) ilk açılışta rastgele üretir ve
# kalıcı volume'da saklar; böylece yeniden başlatmada oturumlar geçerli kalır.
set -eu
umask 077

mkdir -p "$(dirname "$DB_PATH")" "$UPLOAD_DIR" "$RESEARCH_STORAGE_DIR"

if [ -z "${SECRET_KEY:-}" ] || [ "$SECRET_KEY" = "CHANGE_ME_before_production" ]; then
    key_file="$(dirname "$DB_PATH")/.secret_key"
    if [ ! -s "$key_file" ]; then
        python -c "import secrets; print(secrets.token_hex(32))" > "$key_file.tmp"
        mv "$key_file.tmp" "$key_file"
        echo "entrypoint: SECRET_KEY üretildi ve volume'da saklandı."
    fi
    SECRET_KEY="$(cat "$key_file")"
    export SECRET_KEY
fi

exec "$@"

#!/bin/sh
# APP_KEY verilmemişse ilk açılışta rastgele üretir ve kalıcı volume'da saklar.
set -eu
umask 077

mkdir -p storage/app/private storage/framework/cache/data storage/framework/sessions storage/logs

if [ -z "${APP_KEY:-}" ]; then
    key_file=storage/app/private/.app_key
    if [ ! -s "$key_file" ]; then
        php -r 'echo "base64:".base64_encode(random_bytes(32));' > "$key_file.tmp"
        mv "$key_file.tmp" "$key_file"
        echo "entrypoint: APP_KEY üretildi ve volume'da saklandı."
    fi
    APP_KEY="$(cat "$key_file")"
    export APP_KEY
fi

php artisan config:cache --quiet
php artisan route:cache --quiet
php artisan view:cache --quiet

exec "$@"

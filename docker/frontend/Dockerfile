# syntax=docker/dockerfile:1
# Laravel frontend imajı. Derleme bağlamı: depo kökü.

# 1) PHP bağımlılıkları (yalnızca üretim). Çalışma imajıyla aynı PHP kullanılır;
#    böylece composer.lock'un sürüm/eklenti gereksinimleri derlemede doğrulanır.
FROM dunglas/frankenphp:1-php8.4-alpine AS vendor
COPY --from=composer:2 /usr/bin/composer /usr/local/bin/composer
ENV COMPOSER_ALLOW_SUPERUSER=1
WORKDIR /app
COPY frontend/composer.json frontend/composer.lock ./
RUN composer install --no-dev --no-interaction --no-progress --no-scripts --no-autoloader --prefer-dist
COPY frontend/ ./
RUN composer dump-autoload --no-dev --optimize --no-scripts

# 2) Vite derlemesi (Tailwind, vendor içindeki Blade dosyalarını da tarar)
FROM node:22-alpine AS assets
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
COPY --from=vendor /app/vendor/laravel/framework/src/Illuminate/Pagination ./vendor/laravel/framework/src/Illuminate/Pagination
RUN npm run build

# 3) Çalışma imajı: tek süreçte web sunucusu + PHP
FROM dunglas/frankenphp:1-php8.4-alpine
ENV APP_ENV=production \
    APP_DEBUG=false \
    LOG_CHANNEL=stderr \
    LOG_LEVEL=info \
    SESSION_DRIVER=file \
    CACHE_STORE=file \
    QUEUE_CONNECTION=sync \
    VIEW_COMPILED_PATH=/app/bootstrap/cache/views

# Port 8080 ayrıcalıksızdır; ikilideki dosya yetkisi kaldırılır ki
# cap_drop: ALL altında da çalışabilsin.
RUN apk add --no-cache --virtual .setcap libcap \
    && setcap -r /usr/local/bin/frankenphp \
    && apk del .setcap \
    && adduser -D -u 10001 app \
    && cp "$PHP_INI_DIR/php.ini-production" "$PHP_INI_DIR/php.ini"

COPY docker/frontend/php.ini $PHP_INI_DIR/conf.d/zz-app.ini
COPY docker/frontend/Caddyfile /etc/caddy/Caddyfile
COPY --chmod=755 docker/frontend/entrypoint.sh /usr/local/bin/entrypoint.sh

WORKDIR /app
COPY frontend/ ./
COPY --from=vendor /app/vendor ./vendor
COPY --from=assets /app/public/build ./public/build
RUN php artisan package:discover --ansi \
    && mkdir -p storage bootstrap/cache/views \
    && chown -R app:app storage bootstrap/cache

USER app
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --start-interval=2s --retries=5 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/up"]

ENTRYPOINT ["entrypoint.sh"]
CMD ["frankenphp", "run", "--config", "/etc/caddy/Caddyfile"]

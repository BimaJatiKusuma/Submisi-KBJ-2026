ARG BASE_IMAGE=kbj-php:8.5
FROM ${BASE_IMAGE}

# Contract version baked into the image; also the image tag (producer:<CONTRACT>).
ARG CONTRACT=v1

COPY docker/php.ini /usr/local/etc/php/conf.d/zz-testbed.ini

COPY composer.json composer.lock ./
RUN composer install --no-dev --no-scripts --no-autoloader --no-interaction --no-progress

COPY . .
# Avro writer schemas, single source in scenarios/avro (build context "avro", see infra/build-app.sh).
COPY --from=avro *.avsc resources/avro/
RUN composer dump-autoload --optimize --no-dev \
    && php artisan package:discover --ansi \
    && chown -R www-data:www-data storage bootstrap/cache

ENV SCHEMA_VERSION=${CONTRACT} \
    APP_ENV=production \
    APP_DEBUG=false \
    LOG_CHANNEL=stdout_json \
    PHP_CLI_SERVER_WORKERS=4

USER www-data
EXPOSE 8000

# Built-in server with workers; access log lines go to stderr, app JSON logs to stdout.
CMD ["php", "-S", "0.0.0.0:8000", "-t", "public", "public/index.php"]

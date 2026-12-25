<?php

// Experiment knobs for the consumer, selected through env vars (CLAUDE.md section 6).

return [
    // Contract version this consumer was built for (build-arg CONTRACT, equal to the image tag).
    'schema_version' => env('SCHEMA_VERSION', 'v1'),

    // V2 payload of the cell (dto | entity): selects the Avro reader schema.
    'payload' => env('PAYLOAD', 'dto'),

    // V3: json | avro
    'serde' => env('SERDE', 'json'),

    // V5: skip | retry
    'error_policy' => env('ERROR_POLICY', 'skip'),

    // retry: fixed backoff between attempts on the same message, offset not committed.
    'retry_backoff_ms' => (int) env('RETRY_BACKOFF_MS', 1000),

    'topic' => env('KAFKA_TOPIC', 'pegawai.events'),

    // SERDE=avro: writer schema from Schema Registry, resolved against this consumer's own contract
    // schema resources/avro/pegawai-<payload>.<schema_version>.avsc (reader schema).
    'schema_registry_url' => env('SCHEMA_REGISTRY_URL', 'http://schema-registry:8081'),
    'avro_schema_dir' => resource_path('avro'),
    'group_id' => env('KAFKA_CONSUMER_GROUP_ID', 'pegawai-replika'),

    // broker.address.family=v4: kind pods have no IPv6 route (see DEBUGLOG.md 2026-11-04).
    'kafka_options' => [
        'broker.address.family' => env('KAFKA_BROKER_ADDRESS_FAMILY', 'v4'),
    ],

    'pod' => env('POD_NAME', gethostname()),
];

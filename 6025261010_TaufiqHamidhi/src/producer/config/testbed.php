<?php

// Experiment knobs. Every cell-to-cell variation is selected here through env vars
// (CLAUDE.md section 6); there are no per-cell code branches.

return [
    // Contract version, equal to the image tag (build-arg CONTRACT).
    'schema_version' => env('SCHEMA_VERSION', 'v1'),

    // V2: dto | entity
    'payload' => env('PAYLOAD', 'dto'),

    // V3: json | avro
    'serde' => env('SERDE', 'json'),

    'topic' => env('KAFKA_TOPIC', 'pegawai.events'),

    // SERDE=avro: writer schema resources/avro/pegawai-<payload>.<schema_version>.avsc (copied from
    // scenarios/avro at build time), auto-registered under the subject on first produce.
    'schema_registry_url' => env('SCHEMA_REGISTRY_URL', 'http://schema-registry:8081'),
    'avro_subject' => env('AVRO_SUBJECT', 'pegawai.events-value'),
    'avro_schema_dir' => resource_path('avro'),

    // auto: missing schemas are registered at produce time (baseline, H3 path).
    // ci:   the producer never registers; the harness checks and registers schemas before deployment
    //       (pre-deploy registration arm, DECISIONS.md 2026-11-22). An unregistered schema fails at produce.
    'avro_register' => env('AVRO_REGISTER', 'auto'),

    // Extra librdkafka producer options. acks per design; produce is synchronous (flush per request).
    // broker.address.family=v4: kind pods have no IPv6 route but Docker DNS returns AAAA records,
    // so dual-stack connects stall (see DEBUGLOG.md 2026-11-04).
    'kafka_options' => [
        'acks' => (string) env('KAFKA_ACKS', '1'),
        'broker.address.family' => env('KAFKA_BROKER_ADDRESS_FAMILY', 'v4'),
    ],

    // V1a write path: which source column each request field is written to.
    // Format "field=column,field2=" ; an empty column means the field is not written.
    // Example after a-rename: "unit_kerja=unit". Unset = baseline (field name = column name).
    'source_column_map' => env('SOURCE_COLUMN_MAP', ''),

    'pod' => env('POD_NAME', gethostname()),
];

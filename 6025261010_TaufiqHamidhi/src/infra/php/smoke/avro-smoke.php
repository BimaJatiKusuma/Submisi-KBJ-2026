<?php

// Step 1 smoke test: register pegawai-dto.v1 in Schema Registry, produce one Avro
// message with rdkafka, consume it back, decode, and compare with the original record.

declare(strict_types=1);

require __DIR__ . '/vendor/autoload.php';

use FlixTech\AvroSerializer\Objects\RecordSerializer;
use FlixTech\SchemaRegistryApi\Registry\BlockingRegistry;
use FlixTech\SchemaRegistryApi\Registry\Cache\AvroObjectCacheAdapter;
use FlixTech\SchemaRegistryApi\Registry\CachedRegistry;
use FlixTech\SchemaRegistryApi\Registry\PromisingRegistry;
use GuzzleHttp\Client;

$bootstrap = getenv('KAFKA_BROKERS') ?: 'kafka-smoke:9092';
$srUrl = getenv('SR_URL') ?: 'http://schema-registry:8081';
$topic = getenv('TOPIC') ?: 'smoke.pegawai';
$schemaFile = getenv('SCHEMA_FILE') ?: '/avro/pegawai-dto.v1.avsc';

function out(string $event, array $fields = []): void
{
    echo json_encode(['ts' => (int) (microtime(true) * 1000), 'event' => $event] + $fields) . PHP_EOL;
}

out('versions', [
    'php' => PHP_VERSION,
    'rdkafka_ext' => phpversion('rdkafka'),
    'librdkafka' => sprintf('%d.%d.%d', (RD_KAFKA_VERSION >> 24) & 0xff, (RD_KAFKA_VERSION >> 16) & 0xff, (RD_KAFKA_VERSION >> 8) & 0xff),
]);

$registry = new CachedRegistry(
    new BlockingRegistry(new PromisingRegistry(new Client(['base_uri' => $srUrl]))),
    new AvroObjectCacheAdapter()
);
$serializer = new RecordSerializer($registry, [
    RecordSerializer::OPTION_REGISTER_MISSING_SCHEMAS => true,
    RecordSerializer::OPTION_REGISTER_MISSING_SUBJECTS => true,
]);

$schema = AvroSchema::parse(file_get_contents($schemaFile));
$subject = $topic . '-value';

$eventId = sprintf(
    '%04x%04x-%04x-%04x-%04x-%04x%04x%04x',
    random_int(0, 0xffff), random_int(0, 0xffff), random_int(0, 0xffff),
    random_int(0, 0x0fff) | 0x4000, random_int(0, 0x3fff) | 0x8000,
    random_int(0, 0xffff), random_int(0, 0xffff), random_int(0, 0xffff)
);
$record = [
    'event_id' => $eventId,
    'id' => 1,
    'nip' => '198001012005011001',
    'nama' => 'Budi Santoso',
    'unit_kerja' => 'Direktorat Sumber Daya Manusia',
    'gaji_pokok' => 4500000,
    'tanggal_masuk' => '2005-01-01',
];

$payload = $serializer->encodeRecord($subject, $schema, $record);
$schemaId = unpack('N', substr($payload, 1, 4))[1];
out('encoded', ['subject' => $subject, 'schema_id' => $schemaId, 'bytes' => strlen($payload)]);

// Produce (sync: flush per message, acks=1).
$pconf = new RdKafka\Conf();
$pconf->set('bootstrap.servers', $bootstrap);
$pconf->set('acks', '1');
$producer = new RdKafka\Producer($pconf);
$producer->newTopic($topic)->producev(
    RD_KAFKA_PARTITION_UA,
    0,
    $payload,
    $eventId,
    [
        'x-schema-version' => 'v1',
        'x-event-id' => $eventId,
        'x-produced-at' => (string) (int) (microtime(true) * 1000),
    ]
);
$rc = $producer->flush(10000);
if ($rc !== RD_KAFKA_RESP_ERR_NO_ERROR) {
    out('produce_failed', ['error' => rd_kafka_err2str($rc)]);
    exit(1);
}
out('produced', ['topic' => $topic, 'event_id' => $eventId]);

// Consume until our event_id shows up.
$cconf = new RdKafka\Conf();
$cconf->set('bootstrap.servers', $bootstrap);
$cconf->set('group.id', 'smoke-' . $eventId);
$cconf->set('auto.offset.reset', 'earliest');
$cconf->set('enable.auto.commit', 'false');
$consumer = new RdKafka\KafkaConsumer($cconf);
$consumer->subscribe([$topic]);

$deadline = microtime(true) + 30;
while (microtime(true) < $deadline) {
    $msg = $consumer->consume(1000);
    if ($msg->err === RD_KAFKA_RESP_ERR__PARTITION_EOF || $msg->err === RD_KAFKA_RESP_ERR__TIMED_OUT) {
        continue;
    }
    if ($msg->err !== RD_KAFKA_RESP_ERR_NO_ERROR) {
        out('consume_error', ['error' => $msg->errstr()]);
        continue;
    }
    if ($msg->key !== $eventId) {
        continue;
    }
    $decoded = $serializer->decodeMessage($msg->payload);
    $consumer->commit($msg);
    $match = $decoded === $record;
    out('consumed', [
        'partition' => $msg->partition,
        'offset' => $msg->offset,
        'headers' => $msg->headers,
        'decoded' => $decoded,
        'match' => $match,
    ]);
    $consumer->close();
    out($match ? 'SMOKE_OK' : 'SMOKE_MISMATCH');
    exit($match ? 0 : 1);
}

$consumer->close();
out('SMOKE_TIMEOUT');
exit(1);

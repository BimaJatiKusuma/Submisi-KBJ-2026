<?php

namespace App\Kafka;

use AvroSchema;
use FlixTech\AvroSerializer\Objects\RecordSerializer;
use FlixTech\SchemaRegistryApi\Registry\BlockingRegistry;
use FlixTech\SchemaRegistryApi\Registry\Cache\AvroObjectCacheAdapter;
use FlixTech\SchemaRegistryApi\Registry\CachedRegistry;
use FlixTech\SchemaRegistryApi\Registry\PromisingRegistry;
use GuzzleHttp\Client;
use Junges\Kafka\Contracts\KafkaAvroSchemaRegistry;
use Junges\Kafka\Message\KafkaAvroSchema;
use Junges\Kafka\Message\Registry\AvroSchemaRegistry;
use Junges\Kafka\Message\Serializers\AvroSerializer;

/**
 * SERDE=avro: laravel-kafka's AvroSerializer with the writer schema of this image's contract and
 * payload. With AVRO_REGISTER=auto (baseline) missing schemas are auto-registered, so an incompatible
 * schema is rejected by Schema Registry at produce time, after the DB commit (H3 path). With
 * AVRO_REGISTER=ci the producer never registers: the schema must have been registered before deployment.
 */
class AvroSerde
{
    public static function serializer(): AvroSerializer
    {
        $registry = new CachedRegistry(
            new BlockingRegistry(new PromisingRegistry(new Client([
                'base_uri' => config('testbed.schema_registry_url'),
                'timeout' => 10,
            ]))),
            new AvroObjectCacheAdapter()
        );

        $file = sprintf('%s/pegawai-%s.%s.avsc',
            config('testbed.avro_schema_dir'), config('testbed.payload'), config('testbed.schema_version'));
        $schemas = new AvroSchemaRegistry($registry);
        $schemas->addBodySchemaMappingForTopic(config('testbed.topic'), new KafkaAvroSchema(
            config('testbed.avro_subject'),
            KafkaAvroSchemaRegistry::LATEST_VERSION,
            AvroSchema::parse(file_get_contents($file))
        ));

        $register = config('testbed.avro_register') !== 'ci';

        return new AvroSerializer($schemas, new RecordSerializer($registry, [
            RecordSerializer::OPTION_REGISTER_MISSING_SCHEMAS => $register,
            RecordSerializer::OPTION_REGISTER_MISSING_SUBJECTS => $register,
        ]));
    }
}

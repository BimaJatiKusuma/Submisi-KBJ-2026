<?php

namespace App\Kafka;

use App\Console\Commands\ConsumeCommand;
use App\Models\PegawaiReplika;
use AvroSchema;
use FlixTech\AvroSerializer\Objects\RecordSerializer;
use FlixTech\SchemaRegistryApi\Registry\BlockingRegistry;
use FlixTech\SchemaRegistryApi\Registry\Cache\AvroObjectCacheAdapter;
use FlixTech\SchemaRegistryApi\Registry\CachedRegistry;
use FlixTech\SchemaRegistryApi\Registry\PromisingRegistry;
use GuzzleHttp\Client;
use Illuminate\Support\Facades\Log;
use Junges\Kafka\Contracts\ConsumerMessage;
use Junges\Kafka\Contracts\MessageConsumer;
use Throwable;

/**
 * Writes one message into pegawai_replika and commits its offset (manual commit).
 *
 * ERROR_POLICY=skip : log the error, commit the offset, move on.
 * ERROR_POLICY=retry: retry the same message with a fixed backoff and no commit,
 *                     so the partition stays blocked until the write succeeds.
 */
class PegawaiHandler
{
    public function __invoke(ConsumerMessage $message, MessageConsumer $consumer): void
    {
        $policy = config('testbed.error_policy');
        $headers = $message->getHeaders() ?? [];
        $context = [
            'event_id' => $headers['x-event-id'] ?? $message->getKey(),
            'partition' => $message->getPartition(),
            'offset' => $message->getOffset(),
            'schema_version' => $headers['x-schema-version'] ?? null,
        ];

        for ($attempt = 1; ; $attempt++) {
            try {
                $this->write($message);
            } catch (Throwable $e) {
                Log::error('consume_failed', $context + [
                    'policy' => $policy,
                    'attempt' => $attempt,
                    'exception' => $e::class,
                    'error' => $e->getMessage(),
                ]);

                if ($policy === 'skip') {
                    $consumer->commit($message);

                    return;
                }
                if (ConsumeCommand::$stopping) {
                    // Leave the offset uncommitted; the next owner of the partition retries it.
                    return;
                }
                usleep(config('testbed.retry_backoff_ms') * 1000);

                continue;
            }

            $consumer->commit($message);
            $producedAt = isset($headers['x-produced-at']) ? (int) $headers['x-produced-at'] : null;
            Log::info('consumed', $context + [
                'attempt' => $attempt,
                'e2e_ms' => $producedAt ? (int) floor(microtime(true) * 1000) - $producedAt : null,
            ]);

            return;
        }
    }

    /**
     * Plain mapping: fields are read by name, as a typical consumer would (a missing key throws).
     * A v2 consumer reads the fields of its own contract and maps them back to the v1 columns of
     * pegawai_replika, which V1b does not change.
     */
    private function write(ConsumerMessage $message): void
    {
        $p = $this->decode($message);
        $version = config('testbed.schema_version');

        if ($version === 'v2-add-required' && ! isset($p['email'])) {
            // Required by contract v2; pegawai_replika has no email column, so it is not stored.
            throw new \UnexpectedValueException('missing required field: email');
        }

        $row = [
            'id' => $p['id'],
            'event_id' => $p['event_id'],
            'nip' => $p['nip'],
            'nama' => $version === 'v2-rename-field' ? $p['nama_lengkap'] : $p['nama'],
            'unit_kerja' => $version === 'v2-drop-field' ? null : $p['unit_kerja'],
            'gaji_pokok' => match ($version) {
                'v2-change-type' => (int) $p['gaji_pokok'],
                'v2-change-meaning' => intdiv($p['gaji_pokok'], 100),  // sen -> rupiah
                default => $p['gaji_pokok'],
            },
            'tanggal_masuk' => $p['tanggal_masuk'],
            'consumed_at' => now()->format('Y-m-d H:i:s.v'),
        ];
        // Entity payload carries the source timestamps; the DTO does not.
        foreach (['created_at', 'updated_at'] as $ts) {
            if (array_key_exists($ts, $p)) {
                $row[$ts] = $p[$ts];
            }
        }

        // Idempotent on redelivery (rebalance, retry after restart).
        PegawaiReplika::query()->upsert([$row], ['event_id'], array_keys(array_diff_key($row, ['event_id' => 1])));
    }

    private function decode(ConsumerMessage $message): array
    {
        return match (config('testbed.serde')) {
            'json' => json_decode((string) $message->getBody(), true, 512, JSON_THROW_ON_ERROR),
            // Writer schema from Schema Registry (by the id in the message), resolved against this
            // consumer's contract schema; an unresolvable field throws and follows the error policy.
            'avro' => self::avro()->decodeMessage((string) $message->getBody(), self::readerSchema()),
            default => throw new \RuntimeException('Unsupported SERDE: '.config('testbed.serde')),
        };
    }

    /** Built once per consumer process; schemas are cached by id. */
    private static function avro(): RecordSerializer
    {
        static $serializer = null;

        return $serializer ??= new RecordSerializer(new CachedRegistry(
            new BlockingRegistry(new PromisingRegistry(new Client([
                'base_uri' => config('testbed.schema_registry_url'),
                'timeout' => 10,
            ]))),
            new AvroObjectCacheAdapter()
        ));
    }

    private static function readerSchema(): AvroSchema
    {
        static $schema = null;

        return $schema ??= AvroSchema::parse(file_get_contents(sprintf('%s/pegawai-%s.%s.avsc',
            config('testbed.avro_schema_dir'), config('testbed.payload'), config('testbed.schema_version'))));
    }
}

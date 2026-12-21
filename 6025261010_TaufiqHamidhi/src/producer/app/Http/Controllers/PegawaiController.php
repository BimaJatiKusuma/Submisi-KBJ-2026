<?php

namespace App\Http\Controllers;

use App\Kafka\AvroSerde;
use App\Models\Pegawai;
use App\Support\PegawaiPayload;
use App\Support\SourceColumns;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Log;
use Junges\Kafka\Facades\Kafka;
use Throwable;

class PegawaiController extends Controller
{
    private const FIELDS = ['event_id', 'nip', 'nama', 'unit_kerja', 'gaji_pokok', 'tanggal_masuk'];

    /**
     * POST /api/pegawai: insert into db-source (autocommit), re-read the row, then produce
     * synchronously. A produce failure (including Avro encoding and Schema Registry errors)
     * happens after the DB commit (H3 path).
     */
    public function store(Request $request): JsonResponse
    {
        $fields = $request->only(self::FIELDS);
        $eventId = (string) ($fields['event_id'] ?? '');
        $t0 = microtime(true);

        try {
            $pegawai = Pegawai::create(SourceColumns::apply($fields));
            $fresh = Pegawai::query()->findOrFail($pegawai->getKey());
            $t1 = microtime(true);
        } catch (Throwable $e) {
            Log::error('db_insert_failed', ['event_id' => $eventId, 'error' => $e->getMessage()]);

            return response()->json(['error' => 'db_insert_failed'], 500);
        }

        $payload = PegawaiPayload::build($fresh, $request->only(['email']));
        $producedAt = (int) floor(microtime(true) * 1000);

        try {
            $publisher = Kafka::publish();
            if (config('testbed.serde') === 'avro') {
                $publisher->usingSerializer(AvroSerde::serializer());
            }
            $publisher
                ->onTopic(config('testbed.topic'))
                ->withConfigOptions(config('testbed.kafka_options'))
                ->withKafkaKey($eventId)
                ->withHeaders([
                    'x-schema-version' => (string) config('testbed.schema_version'),
                    'x-event-id' => $eventId,
                    'x-produced-at' => (string) $producedAt,
                ])
                ->withBody($payload)
                ->send();
        } catch (Throwable $e) {
            Log::error('produce_failed', [
                'event_id' => $eventId,
                'id' => $fresh->getKey(),
                'error' => $e->getMessage(),
            ]);

            return response()->json(['error' => 'produce_failed', 'id' => $fresh->getKey()], 500);
        }

        $t2 = microtime(true);
        Log::info('produced', [
            'event_id' => $eventId,
            'id' => $fresh->getKey(),
            'produced_at' => $producedAt,
            'db_ms' => (int) round(($t1 - $t0) * 1000),
            'produce_ms' => (int) round(($t2 - $t1) * 1000),
            'since_start_ms' => (int) round(($t2 - LARAVEL_START) * 1000),
        ]);

        return response()->json(['id' => $fresh->getKey(), 'event_id' => $eventId], 201);
    }
}

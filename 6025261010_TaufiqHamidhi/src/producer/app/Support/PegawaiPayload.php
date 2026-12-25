<?php

namespace App\Support;

use App\Models\Pegawai;

/**
 * Builds the message body from the re-read row (H1 path: missing attributes become null), then
 * applies the contract version of this image (V1b).
 */
class PegawaiPayload
{
    /** @param  array<string, mixed>  $request  request fields not stored in db-source */
    public static function build(Pegawai $pegawai, array $request = []): array
    {
        $payload = match (config('testbed.payload')) {
            'dto' => self::dto($pegawai),
            'entity' => $pegawai->toArray(),
            default => throw new \InvalidArgumentException('Unknown PAYLOAD: '.config('testbed.payload')),
        };

        return Contract::apply($payload, $request);
    }

    /** DTO v1. Attribute values are passed through as returned by PDO (no casting). */
    private static function dto(Pegawai $p): array
    {
        return [
            'event_id' => $p->event_id,
            'id' => $p->id,
            'nip' => $p->nip,
            'nama' => $p->nama,
            'unit_kerja' => $p->unit_kerja,
            'gaji_pokok' => $p->gaji_pokok,
            'tanggal_masuk' => $p->tanggal_masuk,
        ];
    }
}

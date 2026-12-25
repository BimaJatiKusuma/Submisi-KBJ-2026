<?php

namespace App\Support;

/**
 * V1b: the producer-side code change of each contract version, applied to the v1 payload (dto or
 * entity). The version comes from SCHEMA_VERSION, baked into the image by build-arg CONTRACT, so
 * every contract is built from this one codebase (CLAUDE.md section 6).
 */
class Contract
{
    /**
     * @param  array<string, mixed>  $payload  v1 payload
     * @param  array<string, mixed>  $request  request fields not stored in db-source (email)
     */
    public static function apply(array $payload, array $request): array
    {
        switch (config('testbed.schema_version')) {
            case 'v1':
                break;
            case 'v2-rename-field':
                $payload['nama_lengkap'] = $payload['nama'];
                unset($payload['nama']);
                break;
            case 'v2-drop-field':
                unset($payload['unit_kerja']);
                break;
            case 'v2-add-required':
                $payload['email'] = $request['email'] ?? null;
                break;
            case 'v2-change-type':
                $payload['gaji_pokok'] = (string) $payload['gaji_pokok'];
                break;
            case 'v2-change-meaning':
                // Rupiah -> sen; field name and type unchanged.
                $payload['gaji_pokok'] = $payload['gaji_pokok'] * 100;
                break;
            default:
                throw new \InvalidArgumentException('Unknown SCHEMA_VERSION: '.config('testbed.schema_version'));
        }

        return $payload;
    }
}

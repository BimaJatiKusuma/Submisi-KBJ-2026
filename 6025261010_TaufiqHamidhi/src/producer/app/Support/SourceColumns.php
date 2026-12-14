<?php

namespace App\Support;

/**
 * Maps request fields to source table columns according to SOURCE_COLUMN_MAP.
 *
 * Models the "DB owner already migrated, event module not yet" pattern for H1: the write
 * path follows the new schema, while the payload builder keeps reading the v1 attributes.
 */
class SourceColumns
{
    /** @return array<string, string|null> field => column (null = do not write) */
    public static function map(): array
    {
        $map = [];
        $spec = trim((string) config('testbed.source_column_map'));
        if ($spec === '') {
            return $map;
        }

        foreach (explode(',', $spec) as $pair) {
            [$field, $column] = array_pad(explode('=', trim($pair), 2), 2, '');
            if ($field !== '') {
                $map[$field] = $column === '' ? null : $column;
            }
        }

        return $map;
    }

    /** @param array<string, mixed> $fields */
    public static function apply(array $fields): array
    {
        $map = self::map();
        $row = [];
        foreach ($fields as $field => $value) {
            $column = array_key_exists($field, $map) ? $map[$field] : $field;
            if ($column !== null) {
                $row[$column] = $value;
            }
        }

        return $row;
    }
}

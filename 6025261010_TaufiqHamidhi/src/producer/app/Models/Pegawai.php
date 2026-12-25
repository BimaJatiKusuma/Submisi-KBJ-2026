<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

class Pegawai extends Model
{
    protected $table = 'pegawai';

    // Columns written are decided by App\Support\SourceColumns, not by a fillable list.
    protected $guarded = [];
}

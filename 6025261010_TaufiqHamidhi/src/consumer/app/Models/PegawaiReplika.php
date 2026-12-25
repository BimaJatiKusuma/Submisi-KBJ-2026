<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

class PegawaiReplika extends Model
{
    protected $table = 'pegawai_replika';

    protected $guarded = [];

    // created_at / updated_at come from the payload (entity) or stay null (dto).
    public $timestamps = false;
}

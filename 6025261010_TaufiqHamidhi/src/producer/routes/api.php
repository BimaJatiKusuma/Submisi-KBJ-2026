<?php

use App\Http\Controllers\PegawaiController;
use Illuminate\Support\Facades\Route;

Route::post('/pegawai', [PegawaiController::class, 'store']);

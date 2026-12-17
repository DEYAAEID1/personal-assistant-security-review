<?php

use Illuminate\Support\Facades\Route;
use App\Http\Controllers\AssistantProxyController;

Route::view('/', 'assistant')->name('assistant.home');
Route::match(['GET', 'POST', 'PATCH', 'DELETE'], '/api/{path?}', [AssistantProxyController::class, 'forward'])
    ->where('path', '.*')
    ->name('assistant.api');

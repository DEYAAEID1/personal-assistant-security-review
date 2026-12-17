<?php

namespace App\Http\Controllers;

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Http;
use Illuminate\Http\Response;
use Throwable;

class AssistantProxyController extends Controller
{
    public function forward(Request $request, ?string $path = null)
    {
        $target = 'http://127.0.0.1:8765/api/' . ltrim((string) $path, '/');
        if ($request->getQueryString()) {
            $target .= '?' . $request->getQueryString();
        }

        try {
            if ($path === 'chat/stream') {
                $upstream = Http::timeout(180)
                    ->withOptions(['stream' => true])
                    ->withHeaders([
                        'Accept' => 'text/event-stream',
                        'X-Assistant-Internal-Token' => (string) config('services.assistant.internal_token'),
                    ])
                    ->send($request->method(), $target, [
                        'body' => $request->getContent(),
                        'headers' => ['Content-Type' => $request->header('Content-Type', 'application/json')],
                    ]);
                $stream = $upstream->toPsrResponse()->getBody();

                return response()->stream(function () use ($stream) {
                    while (!$stream->eof()) {
                        $chunk = $stream->read(2048);
                        if ($chunk === '') {
                            continue;
                        }
                        echo $chunk;
                        if (ob_get_level() > 0) {
                            @ob_flush();
                        }
                        flush();
                    }
                }, $upstream->status(), [
                    'Content-Type' => 'text/event-stream; charset=utf-8',
                    'Cache-Control' => 'no-cache, no-transform',
                    'X-Accel-Buffering' => 'no',
                ]);
            }

            $upstream = Http::timeout(180)
                ->withHeaders([
                    'Accept' => 'application/json',
                    'X-Assistant-Internal-Token' => (string) config('services.assistant.internal_token'),
                ])
                ->send($request->method(), $target, [
                    'body' => $request->getContent(),
                    'headers' => ['Content-Type' => $request->header('Content-Type', 'application/json')],
                ]);

            return response($upstream->body(), $upstream->status())
                ->header('Content-Type', $upstream->header('Content-Type', 'application/json; charset=utf-8'))
                ->header('Cache-Control', 'no-store');
        } catch (Throwable $error) {
            return response([
                'error' => 'تعذر الاتصال بمحرك المساعد المحلي.',
                'service' => 'python-engine',
            ], 503)->header('Cache-Control', 'no-store');
        }
    }
}
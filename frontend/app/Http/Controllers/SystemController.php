<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use Illuminate\View\View;

class SystemController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    /**
     * Python Stack Core: real backend, database, LLM configuration (no secrets) and versions.
     */
    public function index(): View
    {
        $status = null;
        $error = null;

        try {
            $status = $this->api->getSystemStatus();
        } catch (\Throwable) {
            $error = 'Backend servisine ulaşılamadı. FastAPI sunucusunun ('.config('services.api.base_url').') çalıştığını kontrol edin.';
        }

        $frontend = [
            'laravel' => app()->version(),
            'php' => PHP_VERSION,
            'api_base_url_configured' => (bool) config('services.api.base_url'),
            'environment' => app()->environment(),
        ];

        return view('system.index', compact('status', 'error', 'frontend'));
    }
}

<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use Illuminate\View\View;

class MemoryController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    /**
     * Experience memory browser. Lists are loaded client-side from the JSON proxy.
     */
    public function index(): View
    {
        $stats = null;
        $error = null;

        try {
            $stats = $this->api->getExperienceStats();
        } catch (\Throwable) {
            $error = 'Deneyim belleği alınamadı. Backend servisi çalışıyor mu?';
        }

        return view('memory.index', compact('stats', 'error'));
    }
}

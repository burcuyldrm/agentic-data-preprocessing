<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use App\Support\ApiError;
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
        } catch (\Throwable $e) {
            $error = ApiError::message($e, 'Deneyim belleği alınamadı.');
        }

        return view('memory.index', compact('stats', 'error'));
    }
}

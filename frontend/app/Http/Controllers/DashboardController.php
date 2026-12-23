<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use App\Support\ApiError;
use Illuminate\View\View;

class DashboardController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    /**
     * Dashboard built only from real backend aggregates (no placeholder numbers).
     */
    public function index(): View
    {
        $runs = [];
        $stats = null;
        $apiError = null;

        try {
            $stats = $this->api->getRunStats();
            $runs = $this->api->getRuns(['limit' => 8]);
        } catch (\Throwable $e) {
            $apiError = ApiError::message($e, 'Analiz bilgileri alınamadı.');
        }

        // Each panel loads on its own; null means "unknown" and is shown as a dash, never as zero.
        $jobs = $datasets = $memoryStats = $system = null;
        if (! $apiError) {
            $jobs = rescue(fn () => $this->api->getJobs(['limit' => 5]), null, false);
            $datasets = rescue(fn () => $this->api->getDatasets(['limit' => 100]), null, false);
            $memoryStats = rescue(fn () => $this->api->getExperienceStats(), null, false);
            $system = rescue(fn () => $this->api->getSystemStatus(), null, false);
        }

        return view('dashboard', compact('runs', 'jobs', 'datasets', 'stats', 'memoryStats', 'system', 'apiError'));
    }
}

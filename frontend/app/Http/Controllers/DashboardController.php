<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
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
        $jobs = [];
        $datasets = [];
        $stats = null;
        $memoryStats = null;
        $system = null;
        $apiError = null;

        try {
            $stats = $this->api->getRunStats();
            $runs = $this->api->getRuns(['limit' => 8]);
        } catch (\Throwable) {
            $apiError = 'Backend servisine ulaşılamadı. FastAPI sunucusunun çalıştığını kontrol edin.';
        }

        if (! $apiError) {
            try {
                $jobs = $this->api->getJobs(['limit' => 5]);
                $memoryStats = $this->api->getExperienceStats();
                $datasets = $this->api->getDatasets(['limit' => 100]);
                $system = $this->api->getSystemStatus();
            } catch (\Throwable) {
                // Partial data is acceptable; each panel shows its own empty state.
            }
        }

        return view('dashboard', compact('runs', 'jobs', 'datasets', 'stats', 'memoryStats', 'system', 'apiError'));
    }
}

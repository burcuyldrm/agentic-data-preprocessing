<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use Illuminate\View\View;

class DashboardController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    public function index(): View
    {
        $runs = [];
        $memoryStats = ['total_entries' => 0, 'unique_profiles' => 0, 'classification' => 0, 'regression' => 0];
        $datasets = [];
        $apiError = null;

        try {
            $runs = $this->api->getRuns(['limit' => 10]);
        } catch (\Throwable $e) {
            $apiError = 'Backend bağlantısı kurulamadı.';
        }

        try {
            $memoryStats = $this->api->getMemoryStats();
        } catch (\Throwable) {
        }

        try {
            $datasets = $this->api->getDatasets(['limit' => 5]);
        } catch (\Throwable) {
        }

        $stats = [
            'total' => count($runs),
            'completed' => count(array_filter($runs, fn ($r) => $r['status'] === 'completed')),
            'running' => count(array_filter($runs, fn ($r) => $r['status'] === 'running')),
            'failed' => count(array_filter($runs, fn ($r) => $r['status'] === 'failed')),
            'datasets' => count($datasets),
        ];

        return view('dashboard', compact('runs', 'memoryStats', 'datasets', 'stats', 'apiError'));
    }
}

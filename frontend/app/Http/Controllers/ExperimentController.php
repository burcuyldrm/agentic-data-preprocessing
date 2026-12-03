<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use Illuminate\View\View;

class ExperimentController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    public function index(): View
    {
        $runs = [];
        $error = null;

        try {
            $runs = $this->api->getRuns(['limit' => 100]);
        } catch (\Throwable) {
            $error = 'Analiz sonuçları alınamadı.';
        }

        $byMode = ['A' => [], 'B' => [], 'C' => [], 'D' => []];
        foreach ($runs as $run) {
            $mode = $run['experiment_mode'] ?? 'C';
            if (isset($byMode[$mode])) {
                $byMode[$mode][] = $run;
            }
        }

        return view('experiments.index', compact('runs', 'byMode', 'error'));
    }
}

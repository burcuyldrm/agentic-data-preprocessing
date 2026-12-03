<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use Illuminate\Http\Request;
use Illuminate\View\View;

class MemoryController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    public function index(Request $request): View
    {
        $entries = [];
        $stats = ['total_entries' => 0, 'unique_profiles' => 0, 'classification' => 0, 'regression' => 0];
        $error = null;

        $problemType = $request->query('problem_type', '');
        $sortBy = $request->query('sort_by', 'cv_score_avg');

        $params = [
            'limit' => 20,
            'offset' => (int) $request->query('offset', 0),
            'sort_by' => $sortBy,
        ];
        if ($problemType) {
            $params['problem_type'] = $problemType;
        }

        try {
            $stats = $this->api->getMemoryStats();
            $entries = $this->api->getMemory($params);
        } catch (\Throwable) {
            $error = 'Deneyim belleği alınamadı.';
        }

        return view('memory.index', compact('entries', 'stats', 'error', 'problemType', 'sortBy'));
    }
}

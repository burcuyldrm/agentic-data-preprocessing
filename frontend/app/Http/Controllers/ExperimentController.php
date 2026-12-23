<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use Illuminate\Http\Request;
use Illuminate\View\View;

class ExperimentController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    /**
     * A/B/C/D comparison grouped by (dataset, target, seed). Missing modes stay empty.
     */
    public function index(Request $request): View
    {
        $groups = [];
        $datasets = [];
        $error = null;
        $datasetId = ctype_digit((string) $request->query('dataset_id', '')) ? (int) $request->query('dataset_id') : null;

        try {
            $groups = $this->api->compareRuns(array_filter(['dataset_id' => $datasetId]));
            $datasets = $this->api->getDatasets(['limit' => 100]);
        } catch (\Throwable) {
            $error = 'Deney sonuçları alınamadı. Backend servisi çalışıyor mu?';
        }

        return view('experiments.index', compact('groups', 'datasets', 'datasetId', 'error'));
    }
}

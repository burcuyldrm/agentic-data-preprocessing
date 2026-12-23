<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use App\Support\ApiError;
use Illuminate\View\View;

class DatasetController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    /**
     * Dataset discovery: registered datasets plus research-agent search.
     */
    public function index(): View
    {
        $datasets = [];
        $error = null;

        try {
            $datasets = $this->api->getDatasets(['limit' => 100]);
        } catch (\Throwable $e) {
            $error = ApiError::message($e, 'Veri setleri alınamadı.');
        }

        return view('datasets.index', compact('datasets', 'error'));
    }

    /**
     * Full-dataset profile view; the profile itself is computed on demand via the JSON proxy.
     */
    public function profile(int $id): View
    {
        $dataset = [];
        $error = null;

        try {
            $dataset = $this->api->getDataset($id);
        } catch (\Throwable $e) {
            $error = ApiError::status($e) === 404 ? 'Veri seti bulunamadı.' : ApiError::message($e, 'Veri seti bilgileri alınamadı.');
        }

        return view('datasets.profile', compact('dataset', 'error', 'id'));
    }
}

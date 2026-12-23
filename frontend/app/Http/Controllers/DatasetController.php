<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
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
        } catch (\Throwable) {
            $error = 'Veri setleri alınamadı. Backend servisi çalışıyor mu?';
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
            $status = method_exists($e, 'response') ? $e->response?->status() : 0;
            $error = $status === 404 ? 'Veri seti bulunamadı.' : 'Veri seti bilgileri alınamadı.';
        }

        return view('datasets.profile', compact('dataset', 'error', 'id'));
    }
}

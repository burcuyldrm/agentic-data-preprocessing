<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use Illuminate\View\View;

class DatasetController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    public function index(): View
    {
        $datasets = [];
        $error = null;

        try {
            $datasets = $this->api->getDatasets(['limit' => 50]);
        } catch (\Throwable) {
            $error = 'Veri setleri alınamadı.';
        }

        return view('datasets.index', compact('datasets', 'error'));
    }

    public function profile(int $id): View
    {
        $dataset = [];
        $profile = null;
        $error = null;

        try {
            $dataset = $this->api->getDataset($id);
            $profile = $this->api->getDatasetProfile($id);
        } catch (\Throwable $e) {
            $status = method_exists($e, 'response') ? $e->response?->status() : 0;
            $error = $status === 404
                ? 'Bu veri seti için profil henüz oluşturulmamış.'
                : 'Profil bilgileri alınamadı.';
        }

        return view('datasets.profile', compact('dataset', 'profile', 'error', 'id'));
    }
}

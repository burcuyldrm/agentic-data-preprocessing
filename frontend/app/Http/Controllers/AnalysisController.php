<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\View\View;

class AnalysisController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    public function create(): View
    {
        $datasets = [];
        try {
            $datasets = $this->api->getDatasets(['limit' => 50]);
        } catch (\Throwable) {
        }

        return view('analysis.create', compact('datasets'));
    }

    public function store(Request $request): RedirectResponse
    {
        $request->validate([
            'file' => ['required', 'file', 'mimes:csv,txt', 'max:51200'],
            'target' => ['required', 'string', 'max:100'],
            'experiment_mode' => ['required', 'in:A,B,C,D'],
            'max_attempts' => ['required', 'integer', 'min:1', 'max:10'],
        ]);

        $file = $request->file('file');
        $params = [
            'target' => $request->target,
            'experiment_mode' => $request->experiment_mode,
            'max_attempts' => (int) $request->max_attempts,
            'random_seed' => (int) $request->input('random_seed', 42),
        ];

        try {
            $result = $this->api->runAsync(
                $file->getRealPath(),
                $file->getClientOriginalName(),
                $params
            );
            $jobId = $result['job_id'];

            return redirect()->route('analysis.workspace', $jobId);
        } catch (\Throwable $e) {
            $status = method_exists($e, 'response') ? $e->response?->status() : 0;
            $message = match ($status) {
                422 => 'Geçersiz analiz parametreleri. Hedef sütunu ve modu kontrol edin.',
                default => 'Analiz başlatılamadı. Backend çalışıyor mu?',
            };

            return back()->withInput()->with('error', $message);
        }
    }

    public function workspace(string $jobId): View
    {
        return view('analysis.workspace', compact('jobId'));
    }

    public function jobStatus(string $jobId): JsonResponse
    {
        try {
            $status = $this->api->getJobStatus($jobId);

            return response()->json($status);
        } catch (\Throwable $e) {
            $httpStatus = method_exists($e, 'response') ? $e->response?->status() : 500;

            return response()->json(['error' => 'Durum sorgulanamadı.'], $httpStatus ?: 500);
        }
    }

    public function report(int $runId): View
    {
        $run = [];
        $report = null;
        $attempts = [];
        $error = null;

        try {
            $run = $this->api->getRun($runId);
            $attempts = $this->api->getRunAttempts($runId);
        } catch (\Throwable $e) {
            $error = 'Analiz detayları alınamadı.';
        }

        try {
            $report = $this->api->getRunReport($runId);
        } catch (\Throwable) {
            // Report may not exist yet
        }

        return view('analysis.report', compact('run', 'report', 'attempts', 'error', 'runId'));
    }

    public function history(Request $request): View|RedirectResponse
    {
        $runs = [];
        $error = null;
        $statusFilter = $request->query('status', '');

        $params = ['limit' => 20, 'offset' => (int) $request->query('offset', 0)];
        if ($statusFilter) {
            $params['status'] = $statusFilter;
        }

        try {
            $runs = $this->api->getRuns($params);
        } catch (\Throwable $e) {
            $status = method_exists($e, 'response') ? $e->response?->status() : 0;
            if ($status === 401) {
                session()->forget(['api_token', 'user_email']);

                return redirect()->route('login')->with('error', 'Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.');
            }
            $error = $status === 0
                ? 'Backend\'e bağlanılamadı. Servis çalışıyor mu?'
                : 'Analiz geçmişi alınamadı. (HTTP '.$status.')';
        }

        return view('analysis.history', compact('runs', 'error', 'statusFilter'));
    }

    public function apiRuns(Request $request): JsonResponse
    {
        try {
            $params = ['limit' => (int) $request->query('limit', 20)];
            if ($request->query('status')) {
                $params['status'] = $request->query('status');
            }
            $runs = $this->api->getRuns($params);

            return response()->json($runs);
        } catch (\Throwable) {
            return response()->json([]);
        }
    }
}

<?php

use App\Http\Controllers\AnalysisController;
use App\Http\Controllers\ApiProxyController;
use App\Http\Controllers\AuthController;
use App\Http\Controllers\DashboardController;
use App\Http\Controllers\DatasetController;
use App\Http\Controllers\ExperimentController;
use App\Http\Controllers\MemoryController;
use App\Http\Controllers\SystemController;
use App\Http\Middleware\RequireAuth;
use Illuminate\Support\Facades\Route;

Route::get('/', fn () => redirect()->route('dashboard'));

// Auth routes (unauthenticated)
Route::get('/login', [AuthController::class, 'showLogin'])->name('login');
Route::post('/login', [AuthController::class, 'login'])->middleware('throttle:login')->name('login.post');
Route::get('/register', [AuthController::class, 'showRegister'])->name('register');
Route::post('/register', [AuthController::class, 'register'])->middleware('throttle:register')->name('register.post');
Route::post('/logout', [AuthController::class, 'logout'])->name('logout');

// Protected routes
Route::middleware(RequireAuth::class)->group(function () {
    Route::get('/dashboard', [DashboardController::class, 'index'])->name('dashboard');

    // Analysis lifecycle
    Route::get('/analysis/new', [AnalysisController::class, 'create'])->name('analysis.create');
    Route::post('/analysis', [AnalysisController::class, 'store'])->name('analysis.store');
    Route::get('/analysis/history', [AnalysisController::class, 'history'])->name('analysis.history');
    Route::get('/analysis/workspace', [AnalysisController::class, 'latestWorkspace'])->name('analysis.workspace.latest');
    Route::get('/analysis/{jobId}/workspace', [AnalysisController::class, 'workspace'])->where('jobId', '[A-Za-z0-9\-]+')->name('analysis.workspace');
    Route::get('/analysis/{runId}/report', [AnalysisController::class, 'report'])->whereNumber('runId')->name('analysis.report');

    // JSON polling endpoint (called by browser JS)
    Route::get('/api/job-status/{jobId}', [AnalysisController::class, 'jobStatus'])->where('jobId', '[A-Za-z0-9\-]+')->name('analysis.job-status');
    Route::get('/api/runs', [AnalysisController::class, 'apiRuns'])->name('analysis.api-runs');

    // Datasets
    Route::get('/datasets', [DatasetController::class, 'index'])->name('datasets.index');
    Route::get('/datasets/{id}/profile', [DatasetController::class, 'profile'])->whereNumber('id')->name('datasets.profile');

    // Experiments
    Route::get('/experiments', [ExperimentController::class, 'index'])->name('experiments.index');

    // Experience Memory
    Route::get('/memory', [MemoryController::class, 'index'])->name('memory.index');

    // Python Stack Core
    Route::get('/system', [SystemController::class, 'index'])->name('system.index');

    // Browser JSON endpoints (allow-listed FastAPI proxies; token stays server-side)
    Route::prefix('api')->name('api.')->controller(ApiProxyController::class)->group(function () {
        Route::post('/jobs', 'startJob')->middleware('throttle:jobs-start')->name('jobs.start');
        Route::get('/jobs', 'jobs')->name('jobs.index');
        Route::get('/jobs/{jobId}', 'job')->where('jobId', '[A-Za-z0-9\-]+')->name('jobs.show');
        Route::post('/research/search', 'researchSearch')->middleware('throttle:research-search')->name('research.search');
        Route::post('/research/register', 'researchRegister')->middleware('throttle:research-register')->name('research.register');
        Route::post('/datasets/upload', 'uploadDataset')->middleware('throttle:dataset-upload')->name('datasets.upload');
        Route::get('/datasets/{id}/preview', 'datasetPreview')->whereNumber('id')->name('datasets.preview');
        Route::get('/datasets/{id}/profile', 'datasetProfile')->whereNumber('id')->name('datasets.profile');
        Route::get('/memory/experiences', 'memoryExperiences')->name('memory.experiences');
        Route::get('/memory/experiences/{id}', 'memoryExperience')->whereNumber('id')->name('memory.experience');
        Route::get('/system/status', 'systemStatus')->name('system.status');
        Route::get('/runs/{runId}/export', 'exportRun')->whereNumber('runId')->name('runs.export');
    });
});

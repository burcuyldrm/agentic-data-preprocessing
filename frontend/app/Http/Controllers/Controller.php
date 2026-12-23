<?php

namespace App\Http\Controllers;

use Illuminate\Http\Request;

abstract class Controller
{
    /**
     * Positive integer id from the query string; anything else (text, arrays) counts as absent.
     */
    protected function idParam(Request $request, string $key = 'dataset_id'): ?int
    {
        return filter_var($request->query($key), FILTER_VALIDATE_INT, ['options' => ['min_range' => 1]]) ?: null;
    }
}

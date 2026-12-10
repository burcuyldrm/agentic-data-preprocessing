<?php

return [

    /*
    |--------------------------------------------------------------------------
    | Third Party Services
    |--------------------------------------------------------------------------
    |
    | This file is for storing the credentials for third party services such
    | as Resend, Postmark, AWS, and more. This file provides the de facto
    | location for this type of information, allowing packages to have
    | a conventional file to locate the various service credentials.
    |
    */

    'postmark' => [
        'key' => env('POSTMARK_API_KEY'),
    ],

    'resend' => [
        'key' => env('RESEND_API_KEY'),
    ],

    'ses' => [
        'key' => env('AWS_ACCESS_KEY_ID'),
        'secret' => env('AWS_SECRET_ACCESS_KEY'),
        'region' => env('AWS_DEFAULT_REGION', 'us-east-1'),
    ],

    'slack' => [
        'notifications' => [
            'bot_user_oauth_token' => env('SLACK_BOT_USER_OAUTH_TOKEN'),
            'channel' => env('SLACK_BOT_USER_DEFAULT_CHANNEL'),
        ],
    ],

    'api' => [
        'base_url' => env('API_BASE_URL', 'http://localhost:8000'),
    ],

    /*
    |--------------------------------------------------------------------------
    | Dev Auto-Login (local development only)
    |--------------------------------------------------------------------------
    | When DEV_AUTO_LOGIN=true AND APP_ENV=local, the application automatically
    | registers (if needed) and logs in the dev test account, bypassing the
    | manual login form. NEVER enable this in production.
    */
    'dev_auto_login' => [
        'enabled'  => env('DEV_AUTO_LOGIN', false),
        'email'    => env('DEV_AUTO_LOGIN_EMAIL', 'dev@adi-dev.dev'),
        'password' => env('DEV_AUTO_LOGIN_PASSWORD', 'DevLocal1234!'),
    ],

];

<?php

namespace Tests\Feature;

// use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

class ExampleTest extends TestCase
{
    /**
     * Root URL redirects to dashboard (which then redirects to login when unauthenticated).
     */
    public function test_the_application_root_redirects(): void
    {
        $response = $this->get('/');

        $response->assertRedirect('/dashboard');
    }
}

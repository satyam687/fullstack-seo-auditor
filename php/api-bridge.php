<?php
/**
 * Standalone PHP API Bridge Example
 *
 * Demonstrates deploying a lightweight PHP proxy endpoint on shared/LAMP hosting
 * that forwards audit requests to the SitePulse SEO API with server-side credentials.
 *
 * Usage:
 *   SITEPULSE_API_URL=https://seo.yourdomain.com \
 *   SITEPULSE_API_KEY=sp_your_api_key \
 *   php -S 127.0.0.1:8080 php/api-bridge.php
 */

declare(strict_types=1);

require_once __DIR__ . '/SitePulseClient.php';

use SitePulse\SeoClient;

header('Content-Type: application/json; charset=utf-8');

$apiUrl = getenv('SITEPULSE_API_URL') ?: 'http://127.0.0.1:8000';
$apiKey = getenv('SITEPULSE_API_KEY') ?: '';

$client = new SeoClient($apiUrl, $apiKey);
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';

try {
    if ($method === 'GET') {
        echo json_encode([
            'bridge' => 'ok',
            'upstream' => $client->health(),
        ], JSON_PRETTY_PRINT);
        exit;
    }

    if ($method === 'POST') {
        $rawBody = file_get_contents('php://input') ?: '';
        $input = json_decode($rawBody, true);
        if (!is_array($input)) {
            http_response_code(400);
            echo json_encode(['error' => 'Invalid JSON body.']);
            exit;
        }

        $url = trim((string) ($input['url'] ?? ''));
        $html = (string) ($input['html'] ?? '');
        $keyword = trim((string) ($input['target_keyword'] ?? ''));
        $projectId = isset($input['project_id']) ? (int) $input['project_id'] : null;

        if ($html !== '') {
            $result = $client->auditHtml($html, $url ?: 'https://example.com/', $keyword, $projectId);
        } elseif ($url !== '') {
            $result = $client->auditUrl($url, $keyword, $projectId);
        } else {
            http_response_code(422);
            echo json_encode(['error' => 'Provide either "url" or "html".']);
            exit;
        }

        echo json_encode($result, JSON_PRETTY_PRINT);
        exit;
    }

    http_response_code(405);
    echo json_encode(['error' => 'Method not allowed.']);
} catch (Throwable $e) {
    http_response_code(502);
    echo json_encode(['error' => $e->getMessage()]);
}

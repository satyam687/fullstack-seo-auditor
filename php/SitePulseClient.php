<?php
/**
 * SitePulse SEO PHP Client (PHP 8.0+)
 *
 * Lightweight PSR-4-friendly REST client for integrating custom PHP
 * web applications or CMS platforms with the SitePulse SEO API.
 */

declare(strict_types=1);

namespace SitePulse;

use RuntimeException;

final class SeoClient
{
    private string $baseUrl;
    private string $apiKey;
    private int $timeoutSeconds;

    public function __construct(string $baseUrl, string $apiKey = '', int $timeoutSeconds = 15)
    {
        $this->baseUrl = rtrim($baseUrl, '/');
        $this->apiKey = trim($apiKey);
        $this->timeoutSeconds = max(3, $timeoutSeconds);
    }

    /** @return array<string, mixed> */
    public function health(): array
    {
        return $this->request('GET', '/api/v1/health');
    }

    /** @return array<string, mixed> */
    public function auditUrl(string $url, string $targetKeyword = '', ?int $projectId = null): array
    {
        return $this->request('POST', '/api/v1/audits', [
            'mode' => 'url',
            'url' => $url,
            'target_keyword' => $targetKeyword,
            'project_id' => $projectId,
        ]);
    }

    /** @return array<string, mixed> */
    public function auditHtml(
        string $html,
        string $url = 'https://example.com/',
        string $targetKeyword = '',
        ?int $projectId = null
    ): array {
        return $this->request('POST', '/api/v1/audits', [
            'mode' => 'html',
            'html' => $html,
            'url' => $url,
            'target_keyword' => $targetKeyword,
            'project_id' => $projectId,
        ]);
    }

    /** @return array<int, array<string, mixed>> */
    public function listAudits(?int $projectId = null, int $limit = 50): array
    {
        $query = http_build_query(array_filter([
            'project_id' => $projectId,
            'limit' => $limit,
        ], static fn($v) => $v !== null));

        return $this->request('GET', '/api/v1/audits' . ($query ? "?{$query}" : ''));
    }

    /** @return array<string, mixed> */
    public function createProject(string $name, string $domain, string $focusKeyword = '', string $notes = ''): array
    {
        return $this->request('POST', '/api/v1/projects', [
            'name' => $name,
            'domain' => $domain,
            'focus_keyword' => $focusKeyword,
            'notes' => $notes,
        ]);
    }

    /** @return array<string, mixed> */
    public function syncWordPressPost(
        int $postId,
        string $url,
        string $title,
        string $html,
        string $targetKeyword = '',
        ?int $projectId = null
    ): array {
        return $this->request('POST', '/api/v1/wordpress/sync', [
            'post_id' => $postId,
            'url' => $url,
            'title' => $title,
            'html' => $html,
            'target_keyword' => $targetKeyword,
            'project_id' => $projectId,
        ]);
    }

    /**
     * @param array<string, mixed> $params
     * @return array<string, mixed>
     */
    public function generateMeta(array $params): array
    {
        return $this->request('POST', '/api/v1/tools/meta-generator', $params);
    }

    /**
     * @param array<string, mixed>|null $payload
     * @return array<string, mixed>
     */
    private function request(string $method, string $path, ?array $payload = null): array
    {
        if (!function_exists('curl_init')) {
            throw new RuntimeException('PHP cURL extension is required for SitePulse\\SeoClient.');
        }

        $url = $this->baseUrl . $path;
        $ch = curl_init($url);
        if ($ch === false) {
            throw new RuntimeException("Unable to initialize cURL session for {$url}");
        }

        $headers = [
            'Accept: application/json',
            'Content-Type: application/json',
        ];
        if ($this->apiKey !== '') {
            $headers[] = 'X-API-Key: ' . $this->apiKey;
        }

        curl_setopt_array($ch, [
            CURLOPT_CUSTOMREQUEST => $method,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => $this->timeoutSeconds,
            CURLOPT_HTTPHEADER => $headers,
            CURLOPT_FOLLOWLOCATION => false,
        ]);

        if ($payload !== null) {
            $encoded = json_encode($payload, JSON_THROW_ON_ERROR);
            curl_setopt($ch, CURLOPT_POSTFIELDS, $encoded);
        }

        $raw = curl_exec($ch);
        $curlError = curl_error($ch);
        $statusCode = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);

        if ($raw === false) {
            throw new RuntimeException("SitePulse API network error: {$curlError}");
        }

        $decoded = json_decode($raw, true);
        if ($statusCode >= 400) {
            $detail = is_array($decoded) && isset($decoded['detail'])
                ? (string) $decoded['detail']
                : "HTTP {$statusCode}";
            throw new RuntimeException("SitePulse API error ({$statusCode}): {$detail}");
        }

        if (!is_array($decoded)) {
            throw new RuntimeException('SitePulse API returned an invalid JSON response.');
        }

        return $decoded;
    }
}

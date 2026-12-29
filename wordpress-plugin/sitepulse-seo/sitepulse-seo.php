<?php
/**
 * Plugin Name: SitePulse SEO Connector
 * Plugin URI:  https://example.com/sitepulse-seo
 * Description: Connects WordPress posts and pages to the SitePulse SEO API for real-time on-page audits, focus keyword scoring, and automated sync on save.
 * Version:     1.0.0
 * Author:      SitePulse SEO Team
 * License:     GPL-2.0-or-later
 * Text Domain: sitepulse-seo
 */

declare(strict_types=1);

if (!defined('ABSPATH')) {
    exit;
}

final class SitePulse_SEO_Connector
{
    private const OPTION_KEY = 'sitepulse_seo_settings';
    private const META_KEYWORD = '_sitepulse_focus_keyword';
    private const META_SCORE = '_sitepulse_last_score';
    private const META_ISSUES = '_sitepulse_last_issues';

    public static function init(): void
    {
        add_action('admin_menu', [self::class, 'register_settings_page']);
        add_action('admin_init', [self::class, 'register_settings']);
        add_action('add_meta_boxes', [self::class, 'register_metabox']);
        add_action('save_post', [self::class, 'handle_save_post'], 20, 2);
        add_action('wp_ajax_sitepulse_run_audit', [self::class, 'ajax_run_audit']);
    }

    /** @return array{api_url: string, api_key: string, project_id: string, auto_sync: int} */
    private static function get_settings(): array
    {
        $defaults = [
            'api_url' => 'http://127.0.0.1:8000',
            'api_key' => '',
            'project_id' => '',
            'auto_sync' => 1,
        ];
        $saved = get_option(self::OPTION_KEY, []);
        return is_array($saved) ? array_merge($defaults, $saved) : $defaults;
    }

    public static function register_settings_page(): void
    {
        add_options_page(
            __('SitePulse SEO Settings', 'sitepulse-seo'),
            __('SitePulse SEO', 'sitepulse-seo'),
            'manage_options',
            'sitepulse-seo',
            [self::class, 'render_settings_page']
        );
    }

    public static function register_settings(): void
    {
        register_setting(self::OPTION_KEY, self::OPTION_KEY, [
            'type' => 'array',
            'sanitize_callback' => [self::class, 'sanitize_settings'],
        ]);
    }

    /** @param array<string, mixed> $input */
    public static function sanitize_settings($input): array
    {
        $input = is_array($input) ? $input : [];
        return [
            'api_url' => esc_url_raw(rtrim((string) ($input['api_url'] ?? ''), '/')),
            'api_key' => sanitize_text_field((string) ($input['api_key'] ?? '')),
            'project_id' => sanitize_text_field((string) ($input['project_id'] ?? '')),
            'auto_sync' => !empty($input['auto_sync']) ? 1 : 0,
        ];
    }

    public static function render_settings_page(): void
    {
        if (!current_user_can('manage_options')) {
            return;
        }
        $s = self::get_settings();
        ?>
        <div class="wrap">
            <h1><?php esc_html_e('SitePulse SEO Connector', 'sitepulse-seo'); ?></h1>
            <p><?php esc_html_e('Connect WordPress to your SitePulse SEO backend API to audit drafts and sync scores automatically.', 'sitepulse-seo'); ?></p>
            <form method="post" action="options.php">
                <?php settings_fields(self::OPTION_KEY); ?>
                <table class="form-table" role="presentation">
                    <tr>
                        <th scope="row"><label for="sp_api_url">API Base URL</label></th>
                        <td><input name="<?php echo esc_attr(self::OPTION_KEY); ?>[api_url]" id="sp_api_url" type="url" class="regular-text" value="<?php echo esc_attr($s['api_url']); ?>" required></td>
                    </tr>
                    <tr>
                        <th scope="row"><label for="sp_api_key">API Key</label></th>
                        <td><input name="<?php echo esc_attr(self::OPTION_KEY); ?>[api_key]" id="sp_api_key" type="password" class="regular-text" value="<?php echo esc_attr($s['api_key']); ?>" autocomplete="off"></td>
                    </tr>
                    <tr>
                        <th scope="row"><label for="sp_project_id">Project ID (optional)</label></th>
                        <td><input name="<?php echo esc_attr(self::OPTION_KEY); ?>[project_id]" id="sp_project_id" type="number" min="1" class="small-text" value="<?php echo esc_attr($s['project_id']); ?>"></td>
                    </tr>
                    <tr>
                        <th scope="row">Auto-Sync on Save</th>
                        <td>
                            <label>
                                <input name="<?php echo esc_attr(self::OPTION_KEY); ?>[auto_sync]" type="checkbox" value="1" <?php checked(1, (int) $s['auto_sync']); ?>>
                                Run an audit automatically whenever a published post/page is saved
                            </label>
                        </td>
                    </tr>
                </table>
                <?php submit_button(); ?>
            </form>
        </div>
        <?php
    }

    public static function register_metabox(): void
    {
        foreach (['post', 'page'] as $screen) {
            add_meta_box(
                'sitepulse_seo_box',
                __('SitePulse SEO Audit', 'sitepulse-seo'),
                [self::class, 'render_metabox'],
                $screen,
                'side',
                'high'
            );
        }
    }

    public static function render_metabox(\WP_Post $post): void
    {
        wp_nonce_field('sitepulse_meta_save', 'sitepulse_meta_nonce');
        $keyword = (string) get_post_meta($post->ID, self::META_KEYWORD, true);
        $score = get_post_meta($post->ID, self::META_SCORE, true);
        $issues = get_post_meta($post->ID, self::META_ISSUES, true);
        $ajax_nonce = wp_create_nonce('sitepulse_ajax_audit');
        ?>
        <p>
            <label for="sitepulse_focus_keyword"><strong>Focus Keyword</strong></label><br>
            <input type="text" id="sitepulse_focus_keyword" name="sitepulse_focus_keyword" value="<?php echo esc_attr($keyword); ?>" style="width:100%;margin-top:4px;">
        </p>
        <p id="sitepulse_score_readout">
            <?php if ($score !== ''): ?>
                Last SEO Score: <strong><?php echo esc_html((string) $score); ?> / 100</strong>
            <?php else: ?>
                <em>Not audited yet.</em>
            <?php endif; ?>
        </p>
        <?php if (is_array($issues) && !empty($issues)): ?>
            <ul style="margin:6px 0 10px 16px;font-size:12px;">
                <?php foreach (array_slice($issues, 0, 4) as $issue): ?>
                    <?php if (($issue['severity'] ?? '') !== 'passed'): ?>
                        <li><strong><?php echo esc_html(strtoupper((string) ($issue['severity'] ?? 'info'))); ?>:</strong> <?php echo esc_html((string) ($issue['title'] ?? '')); ?></li>
                    <?php endif; ?>
                <?php endforeach; ?>
            </ul>
        <?php endif; ?>
        <button type="button" class="button button-primary" id="sitepulse_audit_btn" style="width:100%;">Run SEO Audit Now</button>
        <script>
        (function() {
            const btn = document.getElementById('sitepulse_audit_btn');
            if (!btn) return;
            btn.addEventListener('click', function() {
                btn.disabled = true;
                btn.textContent = 'Auditing…';
                const data = new URLSearchParams({
                    action: 'sitepulse_run_audit',
                    nonce: '<?php echo esc_js($ajax_nonce); ?>',
                    post_id: '<?php echo (int) $post->ID; ?>',
                    keyword: document.getElementById('sitepulse_focus_keyword').value
                });
                fetch(ajaxurl, { method: 'POST', body: data })
                    .then(r => r.json())
                    .then(res => {
                        const out = document.getElementById('sitepulse_score_readout');
                        if (res.success) {
                            out.innerHTML = 'Latest SEO Score: <strong>' + res.data.overall_score + ' / 100</strong>';
                        } else {
                            out.textContent = 'Error: ' + (res.data || 'Audit failed');
                        }
                    })
                    .catch(() => {
                        document.getElementById('sitepulse_score_readout').textContent = 'Network error contacting API.';
                    })
                    .finally(() => {
                        btn.disabled = false;
                        btn.textContent = 'Run SEO Audit Now';
                    });
            });
        })();
        </script>
        <?php
    }

    public static function handle_save_post(int $post_id, \WP_Post $post): void
    {
        if (defined('DOING_AUTOSAVE') && DOING_AUTOSAVE) {
            return;
        }
        if (!isset($_POST['sitepulse_meta_nonce']) || !wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['sitepulse_meta_nonce'])), 'sitepulse_meta_save')) {
            return;
        }
        if (!current_user_can('edit_post', $post_id)) {
            return;
        }

        $keyword = isset($_POST['sitepulse_focus_keyword'])
            ? sanitize_text_field(wp_unslash($_POST['sitepulse_focus_keyword']))
            : '';
        update_post_meta($post_id, self::META_KEYWORD, $keyword);

        $settings = self::get_settings();
        if ((int) $settings['auto_sync'] === 1 && $post->post_status === 'publish' && $settings['api_key'] !== '') {
            self::sync_post($post_id, $keyword);
        }
    }

    public static function ajax_run_audit(): void
    {
        check_ajax_referer('sitepulse_ajax_audit', 'nonce');
        $post_id = isset($_POST['post_id']) ? (int) $_POST['post_id'] : 0;
        if ($post_id <= 0 || !current_user_can('edit_post', $post_id)) {
            wp_send_json_error('Unauthorized post access.', 403);
        }
        $keyword = isset($_POST['keyword']) ? sanitize_text_field(wp_unslash($_POST['keyword'])) : '';
        update_post_meta($post_id, self::META_KEYWORD, $keyword);

        $result = self::sync_post($post_id, $keyword);
        if (is_wp_error($result)) {
            wp_send_json_error($result->get_error_message(), 502);
        }
        wp_send_json_success($result);
    }

    /** @return array<string, mixed>|\WP_Error */
    private static function sync_post(int $post_id, string $keyword)
    {
        $post = get_post($post_id);
        if (!$post instanceof \WP_Post) {
            return new \WP_Error('not_found', 'Post not found.');
        }
        $settings = self::get_settings();
        if ($settings['api_url'] === '' || $settings['api_key'] === '') {
            return new \WP_Error('missing_config', 'Configure API URL and API Key under Settings → SitePulse SEO.');
        }

        $title = get_the_title($post_id);
        $permalink = get_permalink($post_id) ?: home_url('/');
        $excerpt = wp_strip_all_tags((string) $post->post_excerpt);
        $body_html = apply_filters('the_content', (string) $post->post_content);

        $doc_html = sprintf(
            '<!DOCTYPE html><html lang="%s"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>%s</title><meta name="description" content="%s"><link rel="canonical" href="%s"></head><body><h1>%s</h1>%s</body></html>',
            esc_attr(get_bloginfo('language') ?: 'en'),
            esc_html($title),
            esc_attr($excerpt),
            esc_url($permalink),
            esc_html($title),
            $body_html
        );

        $payload = [
            'post_id' => $post_id,
            'url' => $permalink,
            'title' => $title,
            'html' => $doc_html,
            'target_keyword' => $keyword,
        ];
        if ($settings['project_id'] !== '') {
            $payload['project_id'] = (int) $settings['project_id'];
        }

        $response = wp_remote_post(rtrim($settings['api_url'], '/') . '/api/v1/wordpress/sync', [
            'timeout' => 15,
            'headers' => [
                'Content-Type' => 'application/json',
                'X-API-Key' => $settings['api_key'],
            ],
            'body' => wp_json_encode($payload),
        ]);

        if (is_wp_error($response)) {
            return $response;
        }

        $code = wp_remote_retrieve_response_code($response);
        $decoded = json_decode((string) wp_remote_retrieve_body($response), true);
        if ($code >= 400 || !is_array($decoded)) {
            $msg = is_array($decoded) && isset($decoded['detail']) ? (string) $decoded['detail'] : "HTTP {$code}";
            return new \WP_Error('api_error', $msg);
        }

        if (isset($decoded['overall_score'])) {
            update_post_meta($post_id, self::META_SCORE, (int) $decoded['overall_score']);
        }
        if (isset($decoded['issues']) && is_array($decoded['issues'])) {
            update_post_meta($post_id, self::META_ISSUES, $decoded['issues']);
        }

        return $decoded;
    }
}

SitePulse_SEO_Connector::init();

=== SitePulse SEO Connector ===
Contributors: sitepulse
Requires at least: 6.0
Tested up to: 6.7
Requires PHP: 8.0
Stable tag: 1.0.0
License: GPLv2 or later

Connect WordPress posts and pages directly to your SitePulse SEO backend API.

== Installation ==
1. Copy the `sitepulse-seo` folder into `wp-content/plugins/`.
2. Activate **SitePulse SEO Connector** in WordPress Admin -> Plugins.
3. Open **SitePulse SEO** dashboard -> **Integrations & API** and generate an API key.
4. In WordPress Admin -> Settings -> **SitePulse SEO**, enter your API Base URL and API Key.
5. Edit any post or page and use the **SitePulse SEO Audit** metabox in the sidebar.

== Features ==
* Focus keyword metadata per post/page
* One-click AJAX SEO audit right inside the post editor
* Optional automatic sync when a published post or page is saved
* Nonce verification, capability checks, sanitization, and output escaping

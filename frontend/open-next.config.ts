// @opennextjs/cloudflare build settings. Every page is rendered per request
// (CSP nonce, see src/proxy.ts), so no incremental cache (R2) is configured.
import { defineCloudflareConfig } from "@opennextjs/cloudflare";

export default defineCloudflareConfig({});

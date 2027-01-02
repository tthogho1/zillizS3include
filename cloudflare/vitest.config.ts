import { cloudflareTest } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [
    // Tests use a fake AI binding, so they need no Cloudflare login.
    cloudflareTest({ remoteBindings: false, wrangler: { configPath: "./wrangler.jsonc" } }),
  ],
});

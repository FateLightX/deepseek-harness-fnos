import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  base: '/app/dsh/_console/',
  plugins: [svelte(), tailwindcss()],
  build: { outDir: '../app/ui/console', emptyOutDir: true },
});

import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';

const api = process.env.GHOSTED_API_ORIGIN ?? 'http://localhost:8010';

export default defineConfig({
	plugins: [
		tailwindcss(),
		sveltekit({
			compilerOptions: {
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			// Static pages are prerendered; shop and account pages run in the browser and talk
			// to the API on the same origin (Caddy in production, Vite's proxy in development).
			adapter: adapter({ fallback: '200.html', strict: false })
		})
	],
	server: {
		port: 5173,
		proxy: { '/api': { target: api, changeOrigin: false } }
	},
	preview: {
		proxy: { '/api': { target: api, changeOrigin: false } }
	}
});

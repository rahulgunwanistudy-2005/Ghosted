<script lang="ts">
	import '@fontsource/playfair-display/latin-700.css';
	import '@fontsource-variable/source-serif-4/wght.css';
	import '@fontsource/ibm-plex-sans/latin-400.css';
	import '@fontsource/ibm-plex-sans/latin-500.css';
	import '@fontsource/ibm-plex-sans/latin-600.css';
	import '@fontsource/ibm-plex-mono/latin-400.css';
	import '@fontsource/ibm-plex-mono/latin-500.css';
	import '../app.css';
	import favicon from '#lib/assets/favicon.svg';
	import displayFont from '@fontsource/playfair-display/files/playfair-display-latin-700-normal.woff2?url';
	import SiteHeader from '#lib/components/SiteHeader.svelte';
	import SiteFooter from '#lib/components/SiteFooter.svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<link rel="preload" as="font" type="font/woff2" href={displayFont} crossorigin="anonymous" />
	<meta
		name="description"
		content="Ghosted is a weekly mystery shopper for your own inbound funnel: a fictional buyer knocks on every door and shows you which ones never answer."
	/>
</svelte:head>

<a href="#main" class="ui sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:bg-paper focus:p-2"
	>Skip to content</a
>
<SiteHeader />
<main id="main" class="mx-auto max-w-[1200px] px-5 sm:px-8">
	{@render children()}
</main>
<SiteFooter />

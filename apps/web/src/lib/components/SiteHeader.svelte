<script lang="ts">
	import { page } from '$app/state';
	import ThemeToggle from './ThemeToggle.svelte';

	const links = [
		{ href: '/lab', label: 'Lab' },
		{ href: '/trust', label: 'Trust' },
		{ href: '/app', label: 'Your domains' }
	];
</script>

<header class="border-b border-rule">
	<div class="mx-auto flex max-w-[1200px] flex-wrap items-baseline justify-between gap-x-8 gap-y-2 px-5 py-4 sm:px-8">
		<a href="/" class="font-display text-[1.6rem] font-bold tracking-tight no-underline">Ghosted</a>
		<nav aria-label="Main" class="ui flex items-baseline gap-6 text-sm">
			{#each links as l (l.href)}
				<a
					href={l.href}
					class="no-underline hover:underline"
					aria-current={page.url.pathname.startsWith(l.href) ? 'page' : undefined}
					class:font-semibold={page.url.pathname.startsWith(l.href)}>{l.label}</a
				>
			{/each}
			<ThemeToggle />
		</nav>
	</div>
</header>

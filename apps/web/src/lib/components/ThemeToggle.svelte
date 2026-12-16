<script lang="ts">
	import { onMount } from 'svelte';

	type Mode = 'system' | 'light' | 'dark';
	let mode = $state<Mode>('system');

	onMount(() => {
		const t = localStorage.getItem('ghosted-theme');
		mode = t === 'light' || t === 'dark' ? t : 'system';
	});

	function cycle() {
		mode = mode === 'system' ? 'light' : mode === 'light' ? 'dark' : 'system';
		if (mode === 'system') {
			localStorage.removeItem('ghosted-theme');
			delete document.documentElement.dataset.theme;
		} else {
			localStorage.setItem('ghosted-theme', mode);
			document.documentElement.dataset.theme = mode;
		}
	}
	const label: Record<Mode, string> = { system: 'Theme: system', light: 'Theme: light', dark: 'Theme: dark' };
</script>

<button type="button" class="ui text-sm text-muted underline-offset-4 hover:text-ink hover:underline" onclick={cycle}>
	{label[mode]}
</button>

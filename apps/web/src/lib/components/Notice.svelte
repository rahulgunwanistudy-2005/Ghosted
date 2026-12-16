<script lang="ts">
	import type { Snippet } from 'svelte';

	type Tone = 'error' | 'offline' | 'blocked' | 'empty' | 'info';
	let {
		tone = 'info',
		title,
		children,
		action
	}: { tone?: Tone; title: string; children?: Snippet; action?: Snippet } = $props();

	const bar: Record<Tone, string> = {
		error: 'var(--ghost)',
		offline: 'var(--warn)',
		blocked: 'var(--warn)',
		empty: 'var(--rule-strong)',
		info: 'var(--auto)'
	};
</script>

<div
	class="panel border-l-[3px] px-5 py-4"
	style="border-left-color: {bar[tone]}"
	role={tone === 'error' || tone === 'offline' ? 'alert' : 'status'}
>
	<p class="ui m-0 font-medium">{title}</p>
	{#if children}
		<div class="mt-1 text-[0.95rem] text-muted">{@render children()}</div>
	{/if}
	{#if action}
		<div class="mt-3">{@render action()}</div>
	{/if}
</div>

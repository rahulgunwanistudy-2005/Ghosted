<script lang="ts">
	let { lines = 3, label = 'Loading' }: { lines?: number; label?: string } = $props();
</script>

<div role="status" aria-live="polite" class="space-y-3">
	<span class="sr-only">{label}</span>
	{#each Array(lines) as _, i (i)}
		<div class="skel h-4" style="width: {92 - ((i * 17) % 40)}%"></div>
	{/each}
</div>

<style>
	.skel {
		background: linear-gradient(90deg, var(--sunken) 0%, var(--rule) 50%, var(--sunken) 100%);
		background-size: 200% 100%;
		animation: sheen 1.4s ease-in-out infinite;
		border-radius: 2px;
	}
	@keyframes sheen {
		from {
			background-position: 100% 0;
		}
		to {
			background-position: -100% 0;
		}
	}
</style>

<script lang="ts">
	import type { ReplyKind } from '#lib/api/types.ts';

	// Shape carries the kind as well as colour, so colour is never the only signal.
	let { kind, x = 0, y = 0, r = 5 }: { kind: ReplyKind | 'knock'; x?: number; y?: number; r?: number } =
		$props();
</script>

{#if kind === 'knock'}
	<rect x={x - r * 0.9} y={y - r * 0.9} width={r * 1.8} height={r * 1.8} fill="var(--ink)" />
{:else if kind === 'human'}
	<circle cx={x} cy={y} r={r} fill="var(--human)" />
{:else if kind === 'auto_reply'}
	<path
		d="M {x} {y - r * 1.15} L {x + r * 1.15} {y} L {x} {y + r * 1.15} L {x - r * 1.15} {y} Z"
		fill="var(--auto)"
	/>
{:else if kind === 'bot'}
	<circle cx={x} cy={y} r={r - 0.75} fill="var(--surface)" stroke="var(--auto)" stroke-width="1.5" />
{:else if kind === 'marketing'}
	<rect
		x={x - r * 0.8}
		y={y - r * 0.8}
		width={r * 1.6}
		height={r * 1.6}
		fill="var(--surface)"
		stroke="var(--auto)"
		stroke-width="1.5"
	/>
{:else if kind === 'bounce'}
	<path
		d="M {x - r} {y - r} L {x + r} {y + r} M {x + r} {y - r} L {x - r} {y + r}"
		stroke="var(--warn)"
		stroke-width="2"
	/>
{:else}
	<circle
		cx={x}
		cy={y}
		r={r - 0.75}
		fill="none"
		stroke="var(--muted)"
		stroke-width="1.5"
		stroke-dasharray="2 2"
	/>
{/if}

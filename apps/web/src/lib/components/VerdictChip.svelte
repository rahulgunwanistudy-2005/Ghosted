<script lang="ts">
	let { verdict }: { verdict: string } = $props();
	const LABEL: Record<string, string> = {
		supported: 'Matches your site',
		contradicted: 'Contradicts your site',
		not_covered: 'Not on your site',
		honest_unknown: 'Honest "don\'t know"',
		declined: 'Declined to answer',
		needs_review: 'Needs your review',
		ghosted: 'Ghosted',
		answered: 'Answered'
	};
	const colour = $derived(
		verdict === 'contradicted' || verdict === 'ghosted'
			? 'var(--ghost)'
			: verdict === 'supported' || verdict === 'honest_unknown' || verdict === 'answered'
				? 'var(--human)'
				: verdict === 'needs_review'
					? 'var(--warn)'
					: 'var(--muted)'
	);
</script>

<span class="ui inline-block border px-2 py-0.5 text-xs font-medium" style="color: {colour}; border-color: {colour}; border-radius: 2px">
	{LABEL[verdict] ?? verdict}
</span>

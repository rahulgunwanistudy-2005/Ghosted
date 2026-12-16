<script lang="ts">
	import { ApiError, api } from '#lib/api/client.ts';
	import type { Verdict } from '#lib/api/types.ts';

	let { shopId, verdict, onDone }: { shopId: string; verdict: Verdict; onDone: () => void } = $props();
	let open = $state(false);
	let reason = $state('');
	let decision = $state<'override' | 'upheld'>('override');
	let override = $state('');
	let error = $state<string | null>(null);
	let busy = $state(false);
	const options = $derived(
		verdict.subject_type === 'door'
			? ['answered', 'ghosted']
			: ['supported', 'contradicted', 'not_covered', 'honest_unknown']
	);

	async function send(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = null;
		try {
			await api.challenge(shopId, verdict.id, {
				reason: reason.trim(),
				decision,
				override_verdict: decision === 'override' ? override || null : null
			});
			open = false;
			onDone();
		} catch (err) {
			error = err instanceof ApiError ? err.message : String(err);
		} finally {
			busy = false;
		}
	}
</script>

{#if verdict.challenged}
	<p class="ui m-0 text-xs text-muted">
		Challenged by {verdict.decided_by}: {verdict.challenge_decision === 'override' ? `changed to ${verdict.override_verdict ?? 'not scored'}` : 'verdict kept'}. "{verdict.override_reason}"
	</p>
{:else if !open}
	<button class="ui text-sm underline" onclick={() => (open = true)}>Challenge this</button>
{:else}
	<form class="panel mt-2 p-4" onsubmit={send}>
		<label class="label" for="r-{verdict.id}">Why is this wrong?</label>
		<textarea id="r-{verdict.id}" class="field mt-1 min-h-[4rem]" bind:value={reason} placeholder="That reply came from our CTO, who handles sales."></textarea>
		<fieldset class="ui mt-3 flex flex-wrap gap-4 border-0 p-0 text-sm">
			<legend class="sr-only">Decision</legend>
			<label><input type="radio" bind:group={decision} value="override" /> Change the verdict</label>
			<label><input type="radio" bind:group={decision} value="upheld" /> Keep it, note my reason</label>
		</fieldset>
		{#if decision === 'override'}
			<label class="label mt-3 block" for="o-{verdict.id}">New verdict</label>
			<select id="o-{verdict.id}" class="field mt-1 max-w-[16rem]" bind:value={override}>
				<option value="">Remove from scoring</option>
				{#each options as o (o)}<option value={o}>{o.replace('_', ' ')}</option>{/each}
			</select>
		{/if}
		{#if error}<p class="ui mt-2 text-sm text-ghost">{error}</p>{/if}
		<div class="mt-3 flex gap-2">
			<button class="btn" disabled={busy || reason.trim().length < 5}>Save challenge</button>
			<button type="button" class="btn btn-quiet" onclick={() => (open = false)}>Cancel</button>
		</div>
		<p class="hint mt-2">Recorded in the audit log with your name. The report recomputes.</p>
	</form>
{/if}

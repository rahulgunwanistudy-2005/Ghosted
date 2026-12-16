<script lang="ts">
	import { goto } from '$app/navigation';
	import { ApiError, api } from '#lib/api/client.ts';
	import type { Scenario } from '#lib/api/types.ts';
	import Notice from '#lib/components/Notice.svelte';

	const scenarios: { id: Scenario; title: string; summary: string }[] = [
		{
			id: 'typical',
			title: 'Typical startup',
			summary:
				"Instant auto-reply, a person 26 hours later, an unanswered sales inbox, a bot quoting last year's price, the verification email in spam."
		},
		{
			id: 'well_run',
			title: 'Well run',
			summary:
				'A person replies within minutes with a booking link, the bot is current and hands off to a human, email is authenticated.'
		},
		{
			id: 'ghost_town',
			title: 'Ghost town',
			summary:
				'The form accepts the lead and nothing comes back. The sales alias bounces, support is silent, the chat widget is offline.'
		}
	];

	let scenario = $state<Scenario>('typical');
	let starting = $state(false);
	let error = $state<ApiError | null>(null);

	async function start() {
		starting = true;
		error = null;
		try {
			const { id } = await api.createLabShop(scenario);
			await goto(`/shops/${id}`);
		} catch (e) {
			error = e instanceof ApiError ? e : new ApiError(0, String(e));
			starting = false;
		}
	}
</script>

<svelte:head><title>Lab: watch a full shop in 4 minutes | Ghosted</title></svelte:head>

<div class="grid gap-12 pt-14 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
	<div>
		<h1 class="m-0 text-4xl">Watch a full shop in 4 minutes</h1>
		<p class="prose-col mt-5 text-md">
			The Lab runs a complete shop against Northwind Signals, a fictional sales-analytics company
			with a real website, inboxes, a chat widget and a team that replies on a schedule. Its clock
			is compressed: one real second is 18 simulated minutes, so the 72-hour watch window passes
			in about four minutes.
		</p>
		<p class="prose-col mt-4 text-muted">
			You will still go through the checkpoints a founder sees: confirm Northwind's facts, make
			your predictions, approve the plan, then read the report and challenge anything you
			disagree with. No account needed; nothing leaves the Lab.
		</p>
	</div>

	<form
		class="self-start"
		onsubmit={(e) => {
			e.preventDefault();
			void start();
		}}
	>
		<fieldset class="m-0 border-0 p-0">
			<legend class="label">Choose how Northwind's team behaves</legend>
			<div class="mt-3 divide-y divide-rule border-y border-rule">
				{#each scenarios as s (s.id)}
					<label
						class="grid cursor-pointer grid-cols-[1.25rem_1fr] gap-3 py-4"
						class:bg-sunken={scenario === s.id}
					>
						<input type="radio" name="scenario" value={s.id} bind:group={scenario} class="mt-1.5 accent-[var(--ink)]" />
						<span>
							<span class="ui block font-semibold">{s.title}</span>
							<span class="mt-1 block text-[0.95rem] text-muted">{s.summary}</span>
						</span>
					</label>
				{/each}
			</div>
		</fieldset>
		<button class="btn mt-6" type="submit" disabled={starting}>
			{starting ? 'Starting the shop' : 'Start the Lab shop'}
		</button>
		{#if error}
			<div class="mt-5">
				<Notice tone={error.status === 502 || error.offline ? 'offline' : 'error'} title="The Lab did not start">
					{error.message}
				</Notice>
			</div>
		{/if}
	</form>
</div>

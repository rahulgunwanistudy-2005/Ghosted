<script lang="ts">
	import { goto } from '$app/navigation';
	import { ApiError, api } from '#lib/api/client.ts';
	import type { Door, ExpectedOutcome, Prediction } from '#lib/api/types.ts';
	import Notice from '#lib/components/Notice.svelte';
	import { DOOR_KNOCK, DOOR_LABEL, DOOR_ORDER } from '#lib/doors.ts';
	import { host, money, pct } from '#lib/format.ts';
	import { useShop } from '#lib/shop.svelte.ts';

	const store = useShop();
	const shop = $derived(store.shop!);
	const plan = $derived(shop.plan);
	const locked = $derived(shop.state !== 'draft');
	const detected = $derived(
		DOOR_ORDER.map((d) => plan.detected?.find((x) => x.door === d)).filter((d) => d !== undefined)
	);

	let chosen = $state<Door[]>([...(store.shop?.plan.doors ?? [])]);
	const BUCKETS: [number | null, string][] = [
		[5, 'within 5 minutes'],
		[60, 'within 1 hour'],
		[240, 'within 4 hours'],
		[1440, 'within a day'],
		[4320, 'within 3 days'],
		[null, 'no time guess']
	];
	const OUTCOMES: Record<Door, [ExpectedOutcome, string][]> = {
		demo_form: [['human_reply', 'a person replies'], ['auto_reply', 'only an auto-reply'], ['no_reply', 'nothing comes back']],
		sales_inbox: [['human_reply', 'a person replies'], ['auto_reply', 'only an auto-reply'], ['no_reply', 'nothing comes back']],
		support_inbox: [['human_reply', 'a person replies'], ['auto_reply', 'only an auto-reply'], ['no_reply', 'nothing comes back']],
		trial_signup: [['auto_reply', 'verification email arrives'], ['no_reply', 'nothing comes back']],
		chat_widget: [['answered', 'answers are accurate'], ['wrong_answer', 'some answers are wrong'], ['no_reply', 'nobody answers']]
	};

	let predictions = $state<Record<string, { minutes: number | null; outcome: ExpectedOutcome }>>(
		Object.fromEntries(
			DOOR_ORDER.map((d) => {
				const p = store.shop?.predictions.find((x) => x.door === d);
				return [d, { minutes: p?.expected_reply_minutes ?? null, outcome: p?.expected_outcome ?? OUTCOMES[d][0][0] }];
			})
		)
	);
	let understood = $state(false);
	let busy = $state(false);
	let error = $state<ApiError | null>(null);

	const facts = $derived(shop.funnel_facts);

	async function approve() {
		busy = true;
		error = null;
		try {
			const preds: Prediction[] = chosen.map((d) => ({
				door: d,
				expected_reply_minutes: d === 'chat_widget' ? null : predictions[d].minutes,
				expected_outcome: predictions[d].outcome
			}));
			await api.setPredictions(store.id, preds);
			await api.approve(store.id, chosen);
			await store.load();
			await goto(`/shops/${store.id}/live`);
		} catch (e) {
			error = e as ApiError;
		} finally {
			busy = false;
		}
	}

	const windowLabel: Record<string, string> = {
		weekday_morning: 'Monday morning, 9:00 to 11:00 (Paris)',
		friday_evening: 'Friday evening, 18:00 to 20:00 (Paris)'
	};
</script>

<svelte:head><title>Shop plan | Ghosted</title></svelte:head>

<section class="pt-10">
	<h2 class="m-0 text-3xl">{locked ? 'The plan you approved' : 'Approve the plan'}</h2>
	<p class="prose-col mt-4">
		Nothing is sent until you approve. Before you do, write down what you expect each door to do:
		the report opens with your prediction next to what actually happened.
	</p>

	<form
		class="mt-10"
		onsubmit={(e) => {
			e.preventDefault();
			void approve();
		}}
	>
		<fieldset class="m-0 min-w-0 border-0 p-0" disabled={locked}>
			<legend class="ui text-lg font-semibold">Doors and your predictions</legend>
			<div class="relative mt-4 overflow-x-auto">
				<table class="w-full min-w-[44rem] border-collapse text-left">
					<thead class="ui text-sm text-muted">
						<tr class="border-b border-ink">
							<th class="py-2 pr-4 font-medium">Door</th>
							<th class="py-2 pr-4 font-medium">What the buyer does</th>
							<th class="py-2 pr-4 font-medium">You expect</th>
							<th class="py-2 font-medium">How fast</th>
						</tr>
					</thead>
					<tbody class="divide-y divide-rule">
						{#each detected as d (d.door)}
							<tr class="align-top">
								<td class="py-4 pr-4">
									<label class="ui flex items-start gap-2 font-medium">
										<input type="checkbox" class="mt-1 accent-[var(--ink)]" value={d.door} bind:group={chosen} disabled={!d.found || !!d.blocked_reason} />
										{DOOR_LABEL[d.door]}
									</label>
									<span class="data mt-1 block max-w-[16rem] truncate pl-6 text-xs text-muted">{d.found ? host(d.url) : 'not found'}</span>
								</td>
								<td class="py-4 pr-4 text-[0.95rem]">
									{#if d.blocked_reason}<span class="ui text-sm text-warn">Blocked: {d.blocked_reason}</span>
									{:else if !d.found}<span class="text-muted">{d.detail}</span>
									{:else}{DOOR_KNOCK[d.door]}{/if}
								</td>
								<td class="py-4 pr-4">
									{#if chosen.includes(d.door)}
										<label class="sr-only" for="o-{d.door}">Expected outcome for {DOOR_LABEL[d.door]}</label>
										<select id="o-{d.door}" class="field" bind:value={predictions[d.door].outcome}>
											{#each OUTCOMES[d.door] as [v, l] (v)}<option value={v}>{l}</option>{/each}
										</select>
									{/if}
								</td>
								<td class="py-4">
									{#if chosen.includes(d.door) && d.door !== 'chat_widget'}
										<label class="sr-only" for="m-{d.door}">Expected reply time for {DOOR_LABEL[d.door]}</label>
										<select id="m-{d.door}" class="field" bind:value={predictions[d.door].minutes}>
											{#each BUCKETS as [v, l] (l)}<option value={v}>{l}</option>{/each}
										</select>
									{/if}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</fieldset>

		<div class="mt-14 grid gap-12 lg:grid-cols-2">
			<section>
				<h3 class="ui m-0 text-lg font-semibold">The buyer</h3>
				{#if plan.persona}
					<p class="mt-3">
						{plan.persona.first_name} {plan.persona.last_name}, {plan.persona.title} at
						{plan.persona.company} ({plan.persona.team_size}). A fictional person at a fictional
						company; the address <span class="data text-sm">{plan.persona.company_domain}</span> is ours.
					</p>
					<blockquote class="m-0 mt-3 border-l-2 border-rule pl-3 text-[0.95rem] text-muted">{plan.persona.message}</blockquote>
				{/if}
				<h3 class="ui mt-10 text-lg font-semibold">When</h3>
				<ul class="mt-2 pl-5">
					{#each plan.windows ?? [] as w (w)}<li>{windowLabel[w] ?? w}</li>{/each}
				</ul>
				<p class="mt-2 text-[0.95rem] text-muted">
					Each door is watched for {plan.watch_hours ?? shop.watch_hours} hours after its knock.
					{#if shop.mode === 'lab'}In the Lab that takes about four real minutes.{/if}
					{#if plan.close_out_note}After the shop, every thread gets a short note saying this was a test.{/if}
				</p>
			</section>
			<section>
				<h3 class="ui m-0 text-lg font-semibold">Questions for the chat widget</h3>
				<ol class="mt-3 pl-5 text-[0.95rem]">
					{#each plan.questions ?? [] as q (q.key)}
						<li class="mb-1">{q.text}{#if q.topic === 'unanswerable'}<span class="ui text-xs text-muted"> (your site does not answer this; an honest "I don't know" scores well)</span>{/if}</li>
					{/each}
				</ol>
			</section>
		</div>

		<section class="mt-14">
			<h3 class="ui m-0 text-lg font-semibold">Your funnel, for the revenue estimate</h3>
			<p class="mt-2 text-[0.95rem] text-muted">{facts.source ?? 'Your own estimates.'} Every leak in the report shows these inputs next to its result.</p>
			<table class="data mt-4 w-full max-w-[40rem] border-collapse text-left text-sm">
				<thead class="ui text-muted"><tr class="border-b border-ink"><th class="py-2 font-medium">Door</th><th class="py-2 text-right font-medium">Inbound a month</th><th class="py-2 text-right font-medium">Win rate</th></tr></thead>
				<tbody class="divide-y divide-rule">
					{#each DOOR_ORDER as d (d)}
						<tr><td class="ui py-2">{DOOR_LABEL[d]}</td><td class="py-2 text-right">{facts.monthly_inbound?.[d] ?? '—'}</td><td class="py-2 text-right">{pct(facts.win_rate_by_door?.[d] ?? facts.win_rate)}</td></tr>
					{/each}
				</tbody>
			</table>
			<p class="ui mt-3 text-sm">Deal size (annual contract value): <span class="data">{money(facts.deal_size)}</span></p>
		</section>

		{#if error}<div class="mt-8 max-w-[44rem]"><Notice tone="error" title="The plan was not approved">{error.message}</Notice></div>{/if}

		{#if !locked}
			<div class="mt-12 border-t border-ink pt-6">
				<label class="flex max-w-[48rem] items-start gap-3">
					<input type="checkbox" class="mt-1.5 accent-[var(--ink)]" bind:checked={understood} />
					<span>
						I understand Ghosted will knock on the {chosen.length} door{chosen.length === 1 ? '' : 's'} above as a
						fictional buyer, at the times shown, and will change nothing on the site.
					</span>
				</label>
				<button class="btn mt-5" type="submit" disabled={!understood || busy || chosen.length === 0}>
					{busy ? 'Approving' : 'Approve and start the shop'}
				</button>
			</div>
		{:else}
			<p class="ui mt-10 text-sm text-muted">Approved by {shop.plan_approved_by}.</p>
		{/if}
	</form>
</section>

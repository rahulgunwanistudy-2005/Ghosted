<script lang="ts">
	import { ApiError, api } from '#lib/api/client.ts';
	import type { PublicCheck } from '#lib/api/types.ts';
	import DoorTimeline from '#lib/components/DoorTimeline.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import PublicCheckResult from '#lib/components/PublicCheckResult.svelte';
	import Skeleton from '#lib/components/Skeleton.svelte';
	import recorded from '#lib/fixtures/northwind-typical.json';
	import type { DoorRun, Message } from '#lib/api/types.ts';
	import { money } from '#lib/format.ts';
	import { lanesFrom } from '#lib/timeline.ts';

	const lanes = lanesFrom(
		recorded.doors as DoorRun[],
		recorded.messages as Message[],
		undefined,
		recorded.chat
	);

	let domain = $state('');
	let running = $state(false);
	let error = $state<ApiError | null>(null);
	let result = $state<PublicCheck | null>(null);

	async function check(e: SubmitEvent) {
		e.preventDefault();
		if (!domain.trim()) return;
		running = true;
		error = null;
		result = null;
		try {
			result = await api.publicCheck(domain.trim());
		} catch (err) {
			error = err instanceof ApiError ? err : new ApiError(0, 'The check could not run.');
		} finally {
			running = false;
		}
	}

	const checkpoints = [
		['You prove you own the domain', 'A DNS record or a file on your site. Ghosted re-checks it before every knock and stops if it is gone.'],
		['You tell your team', 'Test shops are announced to the people who answer your inboxes, so nobody is tricked.'],
		['You confirm your own facts', 'Ghosted reads your site and lists what it claims. You confirm, edit or reject each one before any chatbot answer is judged against it.'],
		['You approve the plan', 'Which doors, which questions, which persona, when. Nothing is sent until you say so.'],
		['You review every verdict and fix', '"Challenge this" on any finding. Fixes are drafts you approve, edit or reject; Ghosted never changes your site.']
	];
</script>

<svelte:head>
	<title>Ghosted: find out which doors in your funnel never answer</title>
</svelte:head>

<section class="grid gap-x-16 gap-y-12 pt-14 pb-16 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:pt-20">
	<div class="min-w-0">
		<h1 class="m-0 text-[2.6rem] leading-[1.05] sm:text-5xl">
			Two-thirds of companies never answer their own demo form.
		</h1>
		<p class="ui mt-5 max-w-[52ch] text-sm text-muted">
			Clay requested demos from 6,346 companies in September 2026; two-thirds never wrote back
			(<a href="https://www.clay.com/blog/claygent-experiment-speed-to-lead">source</a>).
			RevenueHero saw 635 of 1,000 B2B sales teams stay silent in 2024
			(<a href="https://www.revenuehero.io/blog/b2b-lead-response-times">source</a>).
		</p>
		<p class="mt-6 max-w-[46ch] text-md leading-relaxed">
			Every one of those founders believes their funnel works. Ghosted is a weekly mystery
			shopper for your own: a fictional buyer knocks on every door, watches what comes back for
			72 hours, and checks each answer against your own site.
		</p>

		<form class="mt-8 max-w-[30rem]" onsubmit={check}>
			<label for="domain" class="label">Check your domain</label>
			<div class="mt-2 flex gap-2">
				<input
					id="domain"
					class="field data"
					name="domain"
					inputmode="url"
					autocomplete="url"
					placeholder="yourcompany.com"
					bind:value={domain}
					aria-describedby="domain-hint"
				/>
				<button class="btn" type="submit" disabled={running || !domain.trim()}>
					{running ? 'Checking' : 'Check'}
				</button>
			</div>
			<p id="domain-hint" class="hint mt-2">
				Reads public pages and DNS only. No account, nothing sent to your team.
			</p>
		</form>

		<p class="ui mt-8 text-sm">
			Or <a href="/lab" class="font-semibold">watch a full shop in 4 minutes</a> against a fictional company.
		</p>
	</div>

	<div class="min-w-0 lg:pt-3">
		<DoorTimeline
			{lanes}
			caption="A recorded Lab run against Northwind Signals, a fictional company. Ghosting Score {recorded.ghosting_score}; {money(
				recorded.revenue_at_risk_monthly
			)} a month at risk on Northwind's own estimates of volume, win rate and deal size."
		/>
	</div>
</section>

<div aria-live="polite">
	{#if running}
		<div class="mt-4 max-w-[60rem]"><Skeleton lines={6} label="Reading public pages and DNS" /></div>
	{:else if error}
		<div class="mt-4 max-w-[40rem]">
			<Notice tone={error.offline ? 'offline' : 'error'} title={error.status === 422 ? 'That is not a domain' : 'The check did not finish'}>
				{error.message}
			</Notice>
		</div>
	{:else if result}
		<PublicCheckResult check={result} />
	{/if}
</div>

<section aria-labelledby="how" class="mt-20 border-t border-rule pt-12">
	<h2 id="how" class="m-0 text-3xl">You decide everything that matters</h2>
	<p class="prose-col mt-4 text-md">
		A real shop has five checkpoints. Ghosted does the tedious part: reading your site, knocking,
		waiting, timing and checking answers. The judgement stays with you.
	</p>
	<ol class="mt-8 grid list-none gap-0 p-0 md:grid-cols-5 md:gap-6">
		{#each checkpoints as [title, body], i (title)}
			<li class="border-t border-ink py-4 md:pt-4">
				<span class="data text-sm text-muted">{i + 1}</span>
				<h3 class="ui mt-1 text-base font-semibold">{title}</h3>
				<p class="mt-2 text-[0.95rem] text-muted">{body}</p>
			</li>
		{/each}
	</ol>
</section>

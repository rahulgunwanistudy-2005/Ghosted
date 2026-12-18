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
			error = err instanceof ApiError ? err : new ApiError(0, 'The search could not run.');
		} finally {
			running = false;
		}
	}

</script>

<svelte:head>
	<title>Ghosted: find out which doors in your funnel never answer</title>
</svelte:head>

<section class="grid gap-x-16 gap-y-12 pt-14 pb-16 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:pt-20">
	<div class="min-w-0">
		<h1 class="m-0 text-[2.6rem] leading-[1.05] sm:text-5xl">
			Two-thirds of companies never answer their own “Book a demo” form.
		</h1>
		<p class="ui mt-4 max-w-[52ch] text-sm text-muted">
			Clay filled in demo forms at 6,346 companies; two-thirds never replied
			(<a href="https://www.clay.com/blog/claygent-experiment-speed-to-lead">Clay, 2026</a>).
			RevenueHero saw 635 of 1,000 B2B sales teams stay silent
			(<a href="https://www.revenuehero.io/blog/b2b-lead-response-times">RevenueHero, 2024</a>).
		</p>
		<p class="mt-6 max-w-[44ch] text-lg leading-relaxed">
			Ghosted sends a fictional buyer through every door of your startup and tells you who
			answered, how fast, and what your bot said.
		</p>

		<p class="mt-8">
			<a href="/lab" class="btn no-underline">Watch a full shop in 4 minutes</a>
		</p>
		<p class="hint mt-2 max-w-[44ch]">Against Northwind Signals, a fictional company. No account needed.</p>

		<form class="mt-10 max-w-[30rem]" onsubmit={check}>
			<label for="domain" class="label">Or find the doors on your own site</label>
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
				<button class="btn btn-quiet" type="submit" disabled={running || !domain.trim()}>
					{running ? 'Looking' : 'Find doors'}
				</button>
			</div>
			<p id="domain-hint" class="hint mt-2">
				Reads your public pages and DNS records; nobody is contacted. Sending the buyer needs proof you own the domain.
			</p>
		</form>
	</div>

	<div class="min-w-0 lg:pt-3">
		<DoorTimeline
			{lanes}
			caption="A recorded Lab run against Northwind Signals, a fictional company. The sales inbox never answered; the chatbot contradicted the site twice; {money(
				recorded.revenue_at_risk_monthly
			)} a month at risk on Northwind's own estimates of volume, win rate and deal size."
		/>
	</div>
</section>

<div aria-live="polite">
	{#if running}
		<div class="mt-4 max-w-[60rem]"><Skeleton lines={6} label="Finding the doors on your site" /></div>
	{:else if error}
		<div class="mt-4 max-w-[40rem]">
			<Notice tone={error.offline ? 'offline' : 'error'} title={error.status === 422 ? 'That is not a domain' : 'The search did not finish'}>
				{error.message}
			</Notice>
		</div>
	{:else if result}
		<PublicCheckResult check={result} />
	{/if}
</div>

<section aria-labelledby="how" class="mt-20 border-t border-rule pt-10">
	<h2 id="how" class="m-0 text-2xl">Nothing is sent until you say so</h2>
	<p class="prose-col mt-3 text-md">
		On your own domain, you prove you own it, tell your team, confirm the facts your site states,
		approve the plan, and review every verdict. Fixes are drafts; Ghosted never changes your site.
		<a href="/trust">What Ghosted does and never does</a>.
	</p>
</section>

<script lang="ts">
	import { ApiError, api } from '#lib/api/client.ts';
	import type { Trust } from '#lib/api/types.ts';
	import Notice from '#lib/components/Notice.svelte';
	import Skeleton from '#lib/components/Skeleton.svelte';
	import { date } from '#lib/format.ts';

	let trust = $state<Trust | null>(null);
	let error = $state<ApiError | null>(null);
	$effect(() => {
		api.trust().then((t) => (trust = t)).catch((e) => (error = e as ApiError));
	});
	const n = new Intl.NumberFormat('en-GB');

	const does = [
		'Reads your public pages and DNS, and lists the facts your site states.',
		'Knocks on the doors you approve, as a fictional buyer at a fictional company, at the times you approve.',
		'Watches for replies for 72 hours, times them, and classifies each one.',
		'Checks chatbot answers against the facts you confirmed, quoting your own page as evidence.',
		'Ranks leaks by estimated revenue at risk and drafts fixes for you to approve.',
		'Sends a short note on each thread afterwards saying it was a test, if you leave that on.'
	];
	const never = [
		'Changes your site, DNS, CRM, inbox rules or chatbot. Fixes are drafts.',
		'Tests a domain whose owner has not verified it, and it re-checks that proof before every knock.',
		'Solves a CAPTCHA, fills a payment field, or gets past a login.',
		'Contacts your customers, or impersonates a real person or company.',
		'Sends email bodies, chat transcripts or personal data to a model provider that trains on inputs.',
		'Pays for a model. Every model is open-weight or on a free tier; paid calls are counted below and must stay at zero.'
	];
</script>

<svelte:head><title>Trust | Ghosted</title></svelte:head>

<section class="pt-14">
	<h1 class="m-0 text-4xl">What Ghosted does, and never does</h1>
	<div class="mt-10 grid gap-12 lg:grid-cols-2">
		<div>
			<h2 class="ui m-0 text-lg font-semibold">Does</h2>
			<ul class="mt-3 pl-5">{#each does as d (d)}<li class="mb-2">{d}</li>{/each}</ul>
		</div>
		<div>
			<h2 class="ui m-0 text-lg font-semibold">Never</h2>
			<ul class="mt-3 pl-5">{#each never as d (d)}<li class="mb-2">{d}</li>{/each}</ul>
		</div>
	</div>

	<section class="mt-14 border-t border-ink pt-8">
		<h2 class="m-0 text-2xl">Data we keep</h2>
		<ul class="prose-col mt-3 pl-5">
			<li>Raw received email is encrypted at rest and deleted after 30 days. Parsed text, timings and verdicts stay with the report.</li>
			<li>Every human decision (claim edits, plan approval, challenges, fix decisions, reply corrections) is in an audit log with who and when.</li>
			<li>Cohort comparisons use only domains whose owners opted in, and you can withdraw at any time.</li>
		</ul>
	</section>

	<section class="mt-14 border-t border-ink pt-8" aria-live="polite">
		<h2 class="m-0 text-2xl">AI use on this server, live</h2>
		{#if error}
			<div class="mt-4 max-w-[40rem]"><Notice tone={error.offline ? 'offline' : 'error'} title="Counters unavailable">{error.message}</Notice></div>
		{:else if !trust}
			<div class="mt-4"><Skeleton lines={4} label="Loading AI counters" /></div>
		{:else}
			<p class="mt-3 text-muted">Counted from every model call Ghosted has logged{trust.since ? ` since ${date(trust.since)}` : ''}.</p>
			<dl class="mt-6 grid max-w-[48rem] grid-cols-2 gap-6 sm:grid-cols-4">
				<div><dt class="ui text-sm text-muted">Calls</dt><dd class="data m-0 text-2xl">{n.format(trust.usage.reduce((a, u) => a + u.calls, 0))}</dd></div>
				<div><dt class="ui text-sm text-muted">Tokens</dt><dd class="data m-0 text-2xl">{n.format(trust.usage.reduce((a, u) => a + u.prompt_tokens + u.completion_tokens, 0))}</dd></div>
				<div><dt class="ui text-sm text-muted">Cache hits</dt><dd class="data m-0 text-2xl">{n.format(trust.usage.reduce((a, u) => a + u.cache_hits, 0))}</dd></div>
				<div><dt class="ui text-sm text-muted">Paid calls</dt><dd class="data m-0 text-2xl" class:text-ghost={trust.paid_calls > 0}>{trust.paid_calls}</dd></div>
			</dl>
			<h3 class="ui mt-10 text-base font-semibold">Models in use</h3>
			<table class="mt-3 w-full max-w-[56rem] border-collapse text-left text-[0.95rem]">
				<thead class="ui text-sm text-muted"><tr class="border-b border-ink"><th class="py-2 font-medium">Provider</th><th class="py-2 font-medium">Model</th><th class="py-2 font-medium">Plan</th><th class="py-2 font-medium">Private content</th></tr></thead>
				<tbody class="divide-y divide-rule">
					{#each trust.chain as p (p.name)}
						<tr><td class="ui py-2">{p.name}</td><td class="data py-2 text-sm">{p.model}</td><td class="py-2">{p.plan}</td><td class="py-2">{p.private_content_allowed ? 'Allowed (does not train on inputs)' : 'Public site text only'}</td></tr>
					{/each}
				</tbody>
			</table>
			<h3 class="ui mt-10 text-base font-semibold">Calls by task</h3>
			<ul class="data mt-2 list-none p-0 text-sm">
				{#each Object.entries(trust.usage_by_task) as [task, calls] (task)}<li>{task.replaceAll('_', ' ')}: {calls}</li>{/each}
			</ul>
		{/if}
	</section>
</section>

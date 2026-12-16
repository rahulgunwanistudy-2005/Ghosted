<script lang="ts">
	import { ApiError, api } from '#lib/api/client.ts';
	import type { Fix, Report, ShopSummary, Verdict } from '#lib/api/types.ts';
	import Notice from '#lib/components/Notice.svelte';
	import Skeleton from '#lib/components/Skeleton.svelte';
	import { DOOR_LABEL, REPLY_LABEL } from '#lib/doors.ts';
	import { minutes, money } from '#lib/format.ts';
	import { useShop } from '#lib/shop.svelte.ts';

	const store = useShop();
	const shop = $derived(store.shop!);
	let report = $state<Report | null>(null);
	let fixes = $state<Fix[]>([]);
	let verdicts = $state<Verdict[]>([]);
	let history = $state<ShopSummary[]>([]);
	let error = $state<ApiError | null>(null);
	let editing = $state<string | null>(null);
	let draft = $state('');

	async function load() {
		try {
			[report, fixes, verdicts, history] = await Promise.all([
				api.report(store.id),
				api.fixes(store.id),
				api.verdicts(store.id),
				api.shops().catch(() => [])
			]);
			error = null;
		} catch (e) {
			error = e as ApiError;
		}
	}
	$effect(() => {
		void shop.state;
		void load();
	});

	async function decide(f: Fix, status: Fix['status'], body?: string) {
		try {
			const updated = await api.decideFix(store.id, f.id, { status, body });
			fixes = fixes.map((x) => (x.id === f.id ? updated : x));
			editing = null;
		} catch (e) {
			error = e as ApiError;
		}
	}

	const leaks = $derived([...(report?.leaks ?? [])].sort((a, b) => b.revenue_at_risk_monthly - a.revenue_at_risk_monthly));
	const previous = $derived(
		history.find((h) => h.id !== shop.id && h.domain === shop.domain && h.mode === shop.mode && h.ghosting_score !== null && Date.parse(h.created_at) < Date.parse(shop.created_at))
	);
	const review = $derived(verdicts.filter((v) => v.effective_verdict === 'needs_review').length);
	const outcomeLabel = (s: string) => s.replace('_', ' ');
</script>

<svelte:head><title>Report | Ghosted</title></svelte:head>

<section class="pt-10">
	{#if error && error.status === 404}
		<Notice tone="empty" title="The report is not ready yet">It appears when the watch window ends and every answer has been checked.</Notice>
	{:else if error}
		<Notice tone={error.offline ? 'offline' : 'error'} title="The report could not be loaded">{error.message}</Notice>
	{:else if !report}
		<Skeleton lines={10} label="Loading the report" />
	{:else}
		<h2 class="m-0 text-3xl">What you expected, and what happened</h2>
		{#if report.predictions.length === 0}
			<p class="mt-3 text-muted">No predictions were made for this shop.</p>
		{:else}
			<div class="relative mt-6 overflow-x-auto">
				<table class="w-full min-w-[40rem] border-collapse text-left">
					<thead class="ui text-sm text-muted"><tr class="border-b border-ink"><th class="py-2 font-medium">Door</th><th class="py-2 font-medium">You expected</th><th class="py-2 font-medium">What happened</th><th class="py-2 font-medium">Gap</th></tr></thead>
					<tbody class="divide-y divide-rule">
						{#each report.predictions as p (p.door)}
							<tr class="align-baseline">
								<td class="ui py-3 text-sm font-medium">{DOOR_LABEL[p.door]}</td>
								<td class="py-3">{outcomeLabel(p.predicted_outcome)}{#if p.predicted_minutes !== null}, <span class="data text-sm">{minutes(p.predicted_minutes)}</span>{/if}</td>
								<td class="py-3" class:text-ghost={p.actual_outcome.includes('no reply') || p.actual_outcome.includes('wrong')}>{p.actual_outcome}{#if p.actual_minutes !== null}, <span class="data text-sm">{minutes(p.actual_minutes)}</span>{/if}</td>
								<td class="py-3 text-[0.95rem] text-muted">{p.gap_note}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}

		<div class="mt-16 grid gap-12 border-t border-ink pt-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
			<div>
				<p class="ui m-0 text-sm text-muted">Ghosting Score</p>
				<p class="data m-0 text-[4.5rem] leading-none font-medium">{report.ghosting_score}<span class="text-xl text-muted">/100</span></p>
				<p class="hint mt-3 max-w-[32ch]">Higher is better. {report.formula.overall}.</p>
				<p class="ui mt-8 mb-0 text-sm text-muted">Revenue at risk a month</p>
				<p class="data m-0 text-3xl text-ghost">{money(report.totals.revenue_at_risk_monthly)}</p>
				<p class="hint mt-2 max-w-[34ch]">An estimate from your own inputs and cited studies. Each leak shows its formula.</p>
				{#if previous}
					<p class="ui mt-8 text-sm">Last shop: <span class="data">{previous.ghosting_score}</span>. Change: <span class="data">{report.ghosting_score - (previous.ghosting_score ?? 0) >= 0 ? '+' : ''}{report.ghosting_score - (previous.ghosting_score ?? 0)}</span>.</p>
				{:else}
					<p class="hint mt-8 max-w-[34ch]">Week-over-week change appears from the second shop on this domain. Cohort comparison is shown only once enough consenting founders have reports; there are not enough yet.</p>
				{/if}
			</div>
			<div>
				<table class="w-full border-collapse text-left">
					<thead class="ui text-sm text-muted"><tr class="border-b border-ink"><th class="py-2 font-medium">Door</th><th class="py-2 text-right font-medium">Score</th><th class="py-2 pl-6 font-medium">Why</th></tr></thead>
					<tbody class="divide-y divide-rule">
						{#each report.doors as d (d.door)}
							<tr class="align-baseline">
								<td class="ui py-3 text-sm font-medium"><a href="/shops/{shop.id}/doors/{d.door}">{DOOR_LABEL[d.door]}</a></td>
								<td class="data py-3 text-right text-lg" class:text-ghost={d.state === 'ghosted'}>{Object.keys(d.components).length ? d.score : '—'}</td>
								<td class="py-3 pl-6 text-[0.95rem]">
									{d.explanation}
									{#if d.reply_kind}<span class="ui text-xs text-muted"> {REPLY_LABEL[d.reply_kind]}</span>{/if}
									<details class="mt-1">
										<summary class="ui cursor-pointer text-xs text-muted">How this score is built</summary>
										<p class="data m-0 mt-1 text-xs">{Object.entries(d.components).map(([k, v]) => `${k.replaceAll('_', ' ')} ${v}`).join(' + ') || 'not scored'}</p>
										<p class="hint m-0 mt-1">{report.formula[d.door]}</p>
									</details>
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</div>

		<section class="mt-16">
			<h2 class="m-0 text-3xl">Leaks, by revenue at risk</h2>
			{#if leaks.length === 0}
				<p class="mt-3 text-muted">No leak with a revenue estimate. Every door answered fast enough.</p>
			{:else}
				<ol class="m-0 mt-6 list-none p-0">
					{#each leaks as l, i (l.title)}
						<li class="grid gap-3 border-t border-rule py-5 md:grid-cols-[2rem_minmax(0,1fr)_10rem]">
							<span class="data text-muted">{i + 1}</span>
							<div>
								<p class="m-0 text-md">{l.title}</p>
								<details class="mt-2">
									<summary class="ui cursor-pointer text-sm text-muted">Show the formula and sources</summary>
									<p class="data m-0 mt-2 text-xs">{l.formula}</p>
									<p class="data m-0 mt-1 text-xs text-muted">{Object.entries(l.inputs).map(([k, v]) => `${k.replaceAll('_', ' ')} = ${v}`).join('; ')}</p>
									<ul class="mt-2 pl-5 text-sm text-muted">{#each l.sources as s (s)}<li>{s}</li>{/each}</ul>
								</details>
							</div>
							<p class="data m-0 text-right text-lg text-ghost">{money(l.revenue_at_risk_monthly)}<span class="ui block text-xs text-muted">a month</span></p>
						</li>
					{/each}
				</ol>
			{/if}
		</section>

		<section class="mt-16">
			<h2 class="m-0 text-3xl">Fix drafts</h2>
			<p class="prose-col mt-3 text-muted">Drafts only. Ghosted never changes your site, inbox rules, CRM or chatbot; approving a draft records your decision so you can apply it yourself.</p>
			{#if fixes.length === 0}<p class="mt-3 text-muted">No fixes suggested.</p>{/if}
			{#each fixes as f (f.id)}
				<article class="mt-6 border-t border-rule pt-5">
					<div class="flex flex-wrap items-baseline justify-between gap-3">
						<h3 class="ui m-0 text-base font-semibold">{f.title}</h3>
						<span class="ui text-sm" class:text-human={f.status === 'approved'} class:text-muted={f.status !== 'approved'}>{f.status === 'draft' ? 'Waiting for you' : f.status === 'approved' ? `Approved by ${f.decided_by}` : `Rejected by ${f.decided_by}`}</span>
					</div>
					{#if editing === f.id}
						<label class="sr-only" for="fx-{f.id}">Edit the draft</label>
						<textarea id="fx-{f.id}" class="field data mt-3 min-h-[10rem] text-sm" bind:value={draft}></textarea>
						<div class="mt-2 flex gap-2"><button class="btn" onclick={() => decide(f, 'approved', draft)}>Save and approve</button><button class="btn btn-quiet" onclick={() => (editing = null)}>Cancel</button></div>
					{:else}
						<pre class="panel mt-3 mb-0 overflow-auto whitespace-pre-wrap p-4 font-mono text-sm">{f.body}</pre>
						<div class="mt-3 flex flex-wrap gap-2">
							{#if f.status !== 'approved'}<button class="btn" onclick={() => decide(f, 'approved')}>Approve</button>{/if}
							<button class="btn btn-quiet" onclick={() => { editing = f.id; draft = f.body; }}>Edit</button>
							{#if f.status !== 'rejected'}<button class="btn btn-quiet" onclick={() => decide(f, 'rejected')}>Reject</button>{/if}
							{#if f.status !== 'draft'}<button class="btn btn-quiet" onclick={() => decide(f, 'draft')}>Undo</button>{/if}
						</div>
					{/if}
				</article>
			{/each}
		</section>

		<section class="mt-16 grid gap-12 lg:grid-cols-2">
			<div>
				<h2 class="m-0 text-2xl">What this shop could not see</h2>
				<ul class="m-0 mt-4 list-none divide-y divide-rule border-y border-rule p-0">
					{#each report.coverage_gaps as g (g.what)}
						<li class="py-3"><p class="ui m-0 text-sm font-medium">{g.what}</p><p class="m-0 mt-1 text-[0.95rem] text-muted">{g.why}</p></li>
					{:else}
						<li class="py-3 text-muted">No gaps recorded.</li>
					{/each}
				</ul>
			</div>
			<div>
				<h2 class="m-0 text-2xl">Why this might be wrong</h2>
				<ul class="mt-4 pl-5 text-[0.95rem]">
					<li>One buyer knocked once per window. A single sample can catch a bad day, or miss one.</li>
					<li>Reply times come from the sender's Date header when it is plausible, otherwise from arrival time.</li>
					<li>Reply types are classified by rules first, then by a model. You can correct any of them on the door page.</li>
					{#if review > 0}<li>{review} answer{review === 1 ? '' : 's'} could not be judged automatically and need your review; they are not scored.</li>{/if}
					<li>Revenue figures multiply your own estimates by response-time effects from cited studies. They are an order of magnitude, not a forecast.</li>
				</ul>
			</div>
		</section>
	{/if}
</section>

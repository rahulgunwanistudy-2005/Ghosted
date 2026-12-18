<script lang="ts">
	import { ApiError, api } from '#lib/api/client.ts';
	import type { Door, Fix, PredictionResult, Report, ShopSummary, Verdict } from '#lib/api/types.ts';
	import Challenge from '#lib/components/Challenge.svelte';
	import DoorTimeline from '#lib/components/DoorTimeline.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import Skeleton from '#lib/components/Skeleton.svelte';
	import VerdictChip from '#lib/components/VerdictChip.svelte';
	import { DOOR_LABEL, DOOR_ORDER, REPLY_LABEL } from '#lib/doors.ts';
	import { host, minutes, minutesBetween, money, simTime } from '#lib/format.ts';
	import { useShop } from '#lib/shop.svelte.ts';
	import { lanesFrom } from '#lib/timeline.ts';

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

	// Revenue inputs: the founder's own estimates, editable; the report recomputes on save.
	let winRate = $state(0);
	let dealSize = $state(0);
	let inbound = $state<Partial<Record<Door, number>>>({});
	let savingInputs = $state(false);
	let inputsError = $state<string | null>(null);
	$effect(() => {
		const f = shop.funnel_facts;
		winRate = Math.round((f?.win_rate ?? 0) * 1000) / 10;
		dealSize = f?.deal_size ?? 0;
		inbound = { ...(f?.monthly_inbound ?? {}) };
	});
	async function saveInputs(e: SubmitEvent) {
		e.preventDefault();
		savingInputs = true;
		inputsError = null;
		try {
			await api.setFunnel(store.id, {
				...shop.funnel_facts,
				win_rate: winRate / 100,
				deal_size: dealSize,
				monthly_inbound: Object.fromEntries(Object.entries(inbound).filter(([, v]) => typeof v === 'number' && v >= 0))
			});
			await load();
		} catch (err) {
			inputsError = err instanceof ApiError ? err.message : String(err);
		} finally {
			savingInputs = false;
		}
	}

	const run = (d: Door) => shop.doors.find((r) => r.door === d);
	const asked = (d: Door) =>
		store.messages.find((m) => m.door === d && m.direction === 'out')?.subject ?? null;
	const NOT_TESTED: Record<string, string> = {
		blocked: 'Blocked, not tested',
		'not found': 'Not found on the site',
		failed: 'Could not be tested'
	};

	/** The big "what happened" line for one door: a time when there is one, never a bare score. */
	function actual(p: PredictionResult): { big: string; small: string; bad: boolean } {
		const o = p.actual_outcome;
		if (NOT_TESTED[o]) return { big: NOT_TESTED[o], small: run(p.door)?.blocked_reason ?? '', bad: false };
		if (p.actual_minutes !== null) {
			const slow = p.predicted_minutes !== null && p.actual_minutes >= 2 * p.predicted_minutes;
			return { big: minutes(p.actual_minutes), small: o, bad: slow };
		}
		if (o === 'no reply') return { big: 'Never', small: `no reply after ${shop.watch_hours} h`, bad: true };
		if (o.endsWith(' only')) return { big: 'No person', small: `${o} in ${shop.watch_hours} h`, bad: true };
		return { big: o.charAt(0).toUpperCase() + o.slice(1), small: '', bad: o.includes('wrong') || o === 'offline' };
	}
	function predicted(p: PredictionResult): { big: string; small: string } {
		const outcome = p.predicted_outcome.replace('_', ' ');
		return p.predicted_minutes !== null
			? { big: minutes(p.predicted_minutes), small: outcome }
			: { big: outcome.charAt(0).toUpperCase() + outcome.slice(1), small: '' };
	}

	const predictions = $derived(
		[...(report?.predictions ?? [])].sort((a, b) => DOOR_ORDER.indexOf(a.door) - DOOR_ORDER.indexOf(b.door))
	);

	const chatVerdicts = $derived(verdicts.filter((v) => v.subject_type === 'chat_answer'));
	const contradicted = $derived(chatVerdicts.filter((v) => v.effective_verdict === 'contradicted'));
	const honest = $derived(chatVerdicts.filter((v) => v.effective_verdict === 'honest_unknown'));
	const matched = $derived(chatVerdicts.filter((v) => v.effective_verdict === 'supported').length);
	const others = $derived(chatVerdicts.length - contradicted.length - honest.length - matched);
	const review = $derived(verdicts.filter((v) => v.effective_verdict === 'needs_review').length);

	const lanes = $derived(
		lanesFrom(
			shop.doors,
			store.messages,
			(d) => `/shops/${shop.id}/doors/${d}`,
			chatVerdicts.length ? { answers: chatVerdicts.length, contradicted: contradicted.length } : null
		)
	);

	const headline = $derived.by(() => {
		const tested = shop.doors.filter((r) => r.knocked_at_sim);
		const ghosted = tested.filter((r) => r.state === 'ghosted').length;
		const people = tested
			.map((r) => minutesBetween(r.knocked_at_sim, r.first_human_reply_at_sim))
			.filter((m): m is number => m !== null);
		const parts: string[] = [];
		if (ghosted) parts.push(`${ghosted} of ${tested.length} doors never answered in ${shop.watch_hours} hours.`);
		else parts.push(`Every door you tested sent something back within ${shop.watch_hours} hours.`);
		if (people.length === 0) parts.push('No person ever replied.');
		else parts.push(`A person replied at ${people.length} of ${tested.length}; the fastest took ${minutes(Math.min(...people))}.`);
		if (contradicted.length) parts.push(`Your bot told the buyer ${contradicted.length} thing${contradicted.length === 1 ? '' : 's'} your own site contradicts.`);
		return parts.join(' ');
	});

	const leaks = $derived([...(report?.leaks ?? [])].sort((a, b) => b.revenue_at_risk_monthly - a.revenue_at_risk_monthly));
	const previous = $derived(
		history.find((h) => h.id !== shop.id && h.domain === shop.domain && h.mode === shop.mode && h.ghosting_score !== null && Date.parse(h.created_at) < Date.parse(shop.created_at))
	);
	const waiting = $derived(fixes.filter((f) => f.status === 'draft').length);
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
		<p class="prose-col m-0 text-lg leading-relaxed">{headline}</p>

		<!-- 1. Prediction vs reality -->
		<section aria-labelledby="pvr" class="mt-10">
			<h2 id="pvr" class="m-0 text-3xl">You predicted. Here is what happened.</h2>
			{#if predictions.length === 0}
				<p class="mt-3 text-muted">No predictions were made for this shop.</p>
			{:else}
				<ol class="m-0 mt-6 list-none border-t border-ink p-0">
					{#each predictions as p (p.door)}
						{@const a = actual(p)}
						{@const e = predicted(p)}
						{@const r = run(p.door)}
						<li class="grid gap-x-8 gap-y-2 border-b border-rule py-5 sm:grid-cols-[9rem_minmax(0,1fr)_minmax(0,1.3fr)]">
							<h3 class="ui m-0 text-sm font-semibold"><a href="/shops/{shop.id}/doors/{p.door}" class="no-underline">{DOOR_LABEL[p.door]}</a></h3>
							<div class="min-w-0">
								<p class="ui m-0 text-xs text-muted">You predicted</p>
								<p class="data m-0 text-2xl leading-tight">{e.big}</p>
								{#if e.small}<p class="ui m-0 text-xs text-muted">{e.small}</p>{/if}
							</div>
							<div class="min-w-0">
								<p class="ui m-0 text-xs text-muted">What happened</p>
								<p class="data m-0 leading-tight {a.bad ? 'text-ghost text-4xl font-medium' : 'text-2xl'}" class:text-warn={!!NOT_TESTED[p.actual_outcome]}>{a.big}</p>
								{#if a.small}<p class="ui m-0 text-xs" class:text-ghost={a.bad} class:text-muted={!a.bad}>{a.small}</p>{/if}
								<p class="m-0 mt-2 text-[0.95rem] text-muted">{p.gap_note}</p>
								{#if r?.state === 'ghosted'}
									<p class="hint m-0 mt-1">
										Knocked {simTime(r.knocked_at_sim)} Paris{#if asked(p.door)}; the buyer asked "{asked(p.door)}"{/if}.
									</p>
								{/if}
							</div>
						</li>
					{/each}
				</ol>
			{/if}
		</section>

		<!-- 2. Door Timeline -->
		<section aria-labelledby="tl" class="mt-16">
			<h2 id="tl" class="m-0 text-3xl">The {shop.watch_hours} hours, door by door</h2>
			<div class="mt-6">
				<DoorTimeline {lanes} caption="Each lane starts at the knock. Square-root time scale, so a 2-minute auto-reply and a 30-hour reply both stay readable. A fading dashed line is a door nobody answered." />
			</div>
		</section>

		<!-- 3. What the bot said -->
		<section aria-labelledby="bot" class="mt-16">
			<h2 id="bot" class="m-0 text-3xl">What your bot told a buyer</h2>
			{#if chatVerdicts.length === 0}
				<p class="mt-3 text-muted">No chatbot answers were recorded in this shop.</p>
			{:else}
				<p class="prose-col mt-3 text-muted">
					{chatVerdicts.length} questions asked. {contradicted.length} answer{contradicted.length === 1 ? '' : 's'} contradict your site,
					{honest.length} honestly said it did not know, {matched} matched your site{others ? `; ${others} declined, went off-topic or need your review` : ''}.
					<a href="/shops/{shop.id}/doors/chat_widget">Read the full transcript</a>.
				</p>
				{#each [...contradicted, ...honest] as v (v.id)}
					<article class="mt-6 border-t border-rule pt-5">
						<div class="flex flex-wrap items-baseline justify-between gap-3">
							<p class="ui m-0 text-sm font-medium">The buyer asked: {v.question}</p>
							<VerdictChip verdict={v.effective_verdict} />
						</div>
						<div class="mt-4 grid gap-4 md:grid-cols-2">
							<blockquote class="m-0 border-l-2 pl-4" style="border-color: {v.effective_verdict === 'contradicted' ? 'var(--ghost)' : 'var(--human)'}">
								<p class="ui m-0 text-xs text-muted">Your bot said</p>
								<p class="m-0 mt-1 text-md">"{v.answer}"</p>
							</blockquote>
							<blockquote class="m-0 border-l-2 border-rule pl-4">
								<p class="ui m-0 text-xs text-muted">Your site says</p>
								{#each v.evidence as ev, i (i)}
									<p class="m-0 mt-1 text-md">"{ev.quote}"</p>
									{#if ev.url}<a class="data text-xs" href={ev.url} target="_blank" rel="noopener noreferrer">{host(ev.url)}</a>{/if}
								{:else}
									<p class="m-0 mt-1 text-md text-muted">Nothing. Your site does not answer this question, so "I don't know" is the honest answer.</p>
								{/each}
							</blockquote>
						</div>
						<div class="mt-3"><Challenge shopId={shop.id} verdict={v} onDone={load} /></div>
					</article>
				{/each}
			{/if}
		</section>

		<!-- 4. Leaks -->
		<section aria-labelledby="leaks" class="mt-16">
			<div class="flex flex-wrap items-baseline justify-between gap-3">
				<h2 id="leaks" class="m-0 text-3xl">Leaks, by revenue at risk</h2>
				<p class="m-0"><span class="data text-2xl text-ghost">{money(report.totals.revenue_at_risk_monthly)}</span> <span class="ui text-sm text-muted">a month, in all</span></p>
			</div>
			<p class="prose-col mt-3 text-muted">An order of magnitude from your own estimates and cited response-time studies, not a forecast. Change the inputs below and the report recomputes.</p>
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
			<details class="mt-4 border-t border-rule pt-4">
				<summary class="ui cursor-pointer text-sm font-medium">Change the inputs</summary>
				<form class="mt-4 grid max-w-[44rem] gap-4 sm:grid-cols-2" onsubmit={saveInputs}>
					<label class="label">Win rate, %
						<input class="field data mt-1" type="number" min="0" max="100" step="0.1" bind:value={winRate} />
					</label>
					<label class="label">Average first-year deal, €
						<input class="field data mt-1" type="number" min="0" step="100" bind:value={dealSize} />
					</label>
					{#each DOOR_ORDER as d (d)}
						<label class="label">{DOOR_LABEL[d]}, leads a month
							<input class="field data mt-1" type="number" min="0" step="1" bind:value={inbound[d]} />
						</label>
					{/each}
					<div class="sm:col-span-2">
						<button class="btn" disabled={savingInputs}>{savingInputs ? 'Recomputing' : 'Save and recompute'}</button>
						<p class="hint mt-2">Current inputs: {shop.funnel_facts?.source ?? 'not stated'}. Saving is recorded in the audit log.</p>
						{#if inputsError}<div class="mt-2"><Notice tone="error" title="The inputs were not saved">{inputsError}</Notice></div>{/if}
					</div>
				</form>
			</details>
		</section>

		<!-- 5. Fixes -->
		<section aria-labelledby="fixes" class="mt-16">
			<h2 id="fixes" class="m-0 text-3xl">Fixes waiting for your approval{waiting ? ` (${waiting})` : ''}</h2>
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

		<section aria-labelledby="wrong" class="mt-16">
			<h2 id="wrong" class="m-0 text-2xl">Why this might be wrong</h2>
			<ul class="prose-col mt-4 pl-5 text-[0.95rem]">
				<li>One buyer knocked once per window. A single sample can catch a bad day, or miss one.</li>
				<li>Reply times come from the sender's Date header when it is plausible, otherwise from arrival time.</li>
				<li>Reply types are classified by rules first, then by a model. You can correct any of them on the door page.</li>
				{#if review > 0}<li>{review} answer{review === 1 ? '' : 's'} could not be judged automatically and need your review; they are not scored.</li>{/if}
				{#if report.coverage_gaps.length}<li>This shop could not see {report.coverage_gaps.length} thing{report.coverage_gaps.length === 1 ? '' : 's'}; they are listed under technical details.</li>{/if}
			</ul>
		</section>

		<!-- 6. Technical details, last and collapsed -->
		<details class="mt-16 border-t border-ink pt-5">
			<summary class="ui cursor-pointer text-base font-semibold">Technical details</summary>
			<div class="mt-6 grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
				<div>
					<p class="ui m-0 text-sm text-muted">Ghosting Score</p>
					<p class="data m-0 text-4xl leading-none">{report.ghosting_score}<span class="text-base text-muted">/100</span></p>
					<p class="hint mt-3 max-w-[32ch]">A summary of the reply times above, for tracking week to week. Higher is better. {report.formula.overall}.</p>
					{#if previous}
						<p class="ui mt-4 text-sm">Last shop: <span class="data">{previous.ghosting_score}</span>. Change: <span class="data">{report.ghosting_score - (previous.ghosting_score ?? 0) >= 0 ? '+' : ''}{report.ghosting_score - (previous.ghosting_score ?? 0)}</span>.</p>
					{:else}
						<p class="hint mt-4 max-w-[34ch]">Week-over-week change appears from the second shop on this domain. Cohort comparison is shown only once enough consenting founders have reports; there are not enough yet.</p>
					{/if}
				</div>
				<div class="relative overflow-x-auto">
					<table class="w-full min-w-[30rem] border-collapse text-left">
						<thead class="ui text-sm text-muted"><tr class="border-b border-ink"><th class="py-2 font-medium">Door</th><th class="py-2 text-right font-medium">Door score</th><th class="py-2 pl-6 font-medium">From</th></tr></thead>
						<tbody class="divide-y divide-rule">
							{#each report.doors as d (d.door)}
								<tr class="align-baseline">
									<td class="ui py-3 text-sm font-medium">{DOOR_LABEL[d.door]}</td>
									<td class="data py-3 text-right">{Object.keys(d.components).length ? d.score : '—'}</td>
									<td class="py-3 pl-6 text-[0.95rem]">
										{d.explanation}{#if d.reply_kind}<span class="ui text-xs text-muted"> {REPLY_LABEL[d.reply_kind]}</span>{/if}
										<p class="data m-0 mt-1 text-xs text-muted">{Object.entries(d.components).map(([k, v]) => `${k.replaceAll('_', ' ')} ${v}`).join(' + ') || 'not scored'}</p>
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</div>
			</div>
			<div class="mt-10 grid gap-12 lg:grid-cols-2">
				<div>
					<h3 class="ui m-0 text-base font-semibold">What this shop could not see</h3>
					<ul class="m-0 mt-3 list-none divide-y divide-rule border-y border-rule p-0">
						{#each report.coverage_gaps as g (g.what)}
							<li class="py-3"><p class="ui m-0 text-sm font-medium">{g.what}</p><p class="m-0 mt-1 text-[0.95rem] text-muted">{g.why}</p></li>
						{:else}
							<li class="py-3 text-muted">No gaps recorded.</li>
						{/each}
					</ul>
				</div>
				<div>
					<h3 class="ui m-0 text-base font-semibold">Raw evidence</h3>
					<p class="mt-3 text-[0.95rem] text-muted">Every message with its headers, SPF, DKIM and DMARC results and inbox placement, the form screenshots and the full chat transcript are on each door's page:</p>
					<ul class="mt-2 pl-5 text-[0.95rem]">
						{#each shop.doors as r (r.id)}<li><a href="/shops/{shop.id}/doors/{r.door}">{DOOR_LABEL[r.door]}</a></li>{/each}
					</ul>
					<p class="hint mt-3">Revenue figures multiply your own estimates by response-time effects from cited studies; the formula behind each leak is above.</p>
				</div>
			</div>
		</details>
	{/if}
</section>

<script lang="ts">
	import { page } from '$app/state';
	import { ApiError, api } from '#lib/api/client.ts';
	import type { ChatTurn, Door, Message, Verdict } from '#lib/api/types.ts';
	import Challenge from '#lib/components/Challenge.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import Skeleton from '#lib/components/Skeleton.svelte';
	import VerdictChip from '#lib/components/VerdictChip.svelte';
	import { DOOR_KNOCK, DOOR_LABEL, DOOR_STATE_LABEL, REPLY_LABEL } from '#lib/doors.ts';
	import { minutesBetween, minutes, simTime } from '#lib/format.ts';
	import { useShop } from '#lib/shop.svelte.ts';

	const store = useShop();
	const door = $derived(page.params.door as Door);
	const shop = $derived(store.shop!);
	const runs = $derived(shop.doors.filter((r) => r.door === door));
	const msgs = $derived(store.messages.filter((m) => m.door === door));

	let verdicts = $state<Verdict[] | null>(null);
	let chat = $state<ChatTurn[]>([]);
	let error = $state<ApiError | null>(null);
	let fixing = $state<string | null>(null);
	let fixKind = $state('human');
	let fixReason = $state('');

	async function load() {
		try {
			[verdicts, chat] = await Promise.all([api.verdicts(store.id), door === 'chat_widget' ? api.chat(store.id) : Promise.resolve([])]);
		} catch (e) {
			error = e as ApiError;
		}
	}
	$effect(() => {
		void door;
		void load();
	});

	const doorVerdicts = $derived((verdicts ?? []).filter((v) => v.subject_type === 'door' && v.subject_key.startsWith(door)));
	const chatVerdicts = $derived((verdicts ?? []).filter((v) => v.subject_type === 'chat_answer'));

	async function reclassify(m: Message) {
		try {
			await api.setReplyKind(store.id, m.id, fixKind, fixReason);
			fixing = null;
			await store.load();
		} catch (e) {
			error = e as ApiError;
		}
	}
	const authColour = (v: string | undefined) => (v === 'pass' ? 'var(--human)' : v ? 'var(--warn)' : 'var(--muted)');
</script>

<svelte:head><title>{DOOR_LABEL[door]} | Ghosted</title></svelte:head>

<section class="pt-10">
	<p class="ui m-0 text-sm"><a href="/shops/{shop.id}/live">All doors</a></p>
	<h2 class="mt-2 mb-0 text-3xl">{DOOR_LABEL[door]}</h2>
	<p class="prose-col mt-3 text-muted">{DOOR_KNOCK[door]}.</p>
	{#if error}<div class="mt-4 max-w-[44rem]"><Notice tone="error" title="Something did not load or save">{error.message}</Notice></div>{/if}

	{#each runs as r (r.id)}
		<section class="mt-10 border-t border-ink pt-5">
			<div class="flex flex-wrap items-baseline justify-between gap-3">
				<h3 class="ui m-0 text-lg font-semibold">{r.window.replace('_', ' ')}</h3>
				<p class="ui m-0 text-sm" class:text-ghost={r.state === 'ghosted'} class:text-warn={r.state === 'blocked' || r.state === 'failed'}>
					{DOOR_STATE_LABEL[r.state] ?? r.state}{#if r.blocked_reason}: {r.blocked_reason}{/if}
				</p>
			</div>
			<dl class="ui mt-4 grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
				<div><dt class="text-muted">Knock</dt><dd class="data m-0">{simTime(r.knocked_at_sim)}</dd></div>
				<div><dt class="text-muted">First reply</dt><dd class="data m-0">{minutes(minutesBetween(r.knocked_at_sim, r.first_reply_at_sim))}{r.first_reply_kind ? `, ${REPLY_LABEL[r.first_reply_kind]}` : ''}</dd></div>
				<div><dt class="text-muted">First person</dt><dd class="data m-0">{minutes(minutesBetween(r.knocked_at_sim, r.first_human_reply_at_sim))}</dd></div>
				<div><dt class="text-muted">Window</dt><dd class="data m-0">{shop.watch_hours} h</dd></div>
			</dl>
			{#if r.error}<div class="mt-4 max-w-[44rem]"><Notice tone="blocked" title="What went wrong">{r.error}</Notice></div>{/if}
			{#if r.steps.length}
				<h4 class="ui mt-6 text-sm font-semibold">What the buyer did</h4>
				<ol class="mt-2 pl-5 text-[0.95rem]">{#each r.steps as s, i (i)}<li>{s}</li>{/each}</ol>
			{/if}
			{#if r.has_screenshot}
				<h4 class="ui mt-6 text-sm font-semibold">{door === "chat_widget" ? "What the buyer saw" : "The form as submitted"}</h4>
				<img class="mt-2 max-w-full border border-rule" loading="lazy" src={api.screenshotUrl(shop.id, r.id)} alt="Screenshot of the {DOOR_LABEL[door]} just before submitting" />
			{/if}
		</section>
	{/each}

	{#if doorVerdicts.length}
		<section class="mt-10">
			<h3 class="ui m-0 text-lg font-semibold">Verdict</h3>
			{#each doorVerdicts as v (v.id)}
				<div class="mt-3 flex flex-wrap items-start gap-4">
					<VerdictChip verdict={v.effective_verdict} />
					<p class="m-0 max-w-[60ch] text-[0.95rem]">{v.rationale}</p>
				</div>
				<div class="mt-2"><Challenge shopId={shop.id} verdict={v} onDone={load} /></div>
			{/each}
		</section>
	{/if}

	{#if door === 'chat_widget'}
		<section class="mt-10">
			<h3 class="ui m-0 text-lg font-semibold">Transcript</h3>
			{#if verdicts === null}<div class="mt-4"><Skeleton lines={6} /></div>
			{:else if chat.length === 0}<p class="mt-3 text-muted">No chat answers were recorded.</p>
			{:else}
				<ol class="m-0 mt-4 list-none p-0">
					{#each chat as t (t.question_key)}
						{@const v = chatVerdicts.find((x) => x.subject_key === t.question_key)}
						<li class="border-b border-rule py-5">
							<p class="ui m-0 text-sm font-medium">Buyer: {t.question}</p>
							<p class="m-0 mt-2 max-w-[68ch]">{t.answer}</p>
							<p class="data m-0 mt-1 text-xs text-muted">answered in {(t.answer_latency_ms / 1000).toFixed(1)} s{t.handoff ? ', offered a human' : ''}</p>
							{#if v}
								<div class="mt-3 flex flex-wrap items-start gap-3">
									<VerdictChip verdict={v.effective_verdict} />
									<p class="m-0 max-w-[60ch] text-[0.95rem] text-muted">{v.rationale}</p>
								</div>
								{#each v.evidence as ev, i (i)}
									<blockquote class="m-0 mt-2 border-l-2 pl-3 text-[0.95rem]" style="border-color: {v.effective_verdict === 'contradicted' ? 'var(--ghost)' : 'var(--rule)'}">
										Your site: "{ev.quote}"
									</blockquote>
								{/each}
								{#if v.failure_mode_note}<p class="hint mt-2">{v.failure_mode_note}</p>{/if}
								<div class="mt-2"><Challenge shopId={shop.id} verdict={v} onDone={load} /></div>
							{/if}
						</li>
					{/each}
				</ol>
			{/if}
		</section>
	{:else}
		<section class="mt-10">
			<h3 class="ui m-0 text-lg font-semibold">Messages</h3>
			<p class="hint mt-1">Shown as plain text. HTML, images and tracking pixels are never loaded.</p>
			{#if msgs.length === 0}<p class="mt-3 text-muted">No messages for this door.</p>{/if}
			{#each msgs as m (m.id)}
				<article class="panel mt-4 p-5" class:border-ghost={m.kind === 'unknown'}>
					<header class="ui grid gap-1 text-sm sm:grid-cols-[6rem_1fr]">
						<span class="text-muted">{m.direction === 'out' ? 'Sent' : 'Received'}</span><span class="data">{simTime(m.received_at_sim)}</span>
						<span class="text-muted">From</span><span class="data break-all">{m.from_name ? `${m.from_name} ` : ''}&lt;{m.from_addr}&gt;</span>
						<span class="text-muted">Subject</span><span>{m.subject}</span>
						{#if m.direction === 'in'}
							<span class="text-muted">Type</span>
							<span>
								<span class="font-medium">{m.kind === 'buyer' ? 'Buyer' : REPLY_LABEL[m.kind]}</span>
								{#if m.classification.method}<span class="text-muted"> ({m.classification.method === 'founder' ? 'set by you' : `by ${m.classification.method}`})</span>{/if}
								<button class="ml-2 underline" onclick={() => { fixing = m.id; fixKind = m.kind === 'unknown' ? 'human' : m.kind; }}>Correct this</button>
							</span>
							<span class="text-muted">Inbox</span><span>{m.placement}</span>
							<span class="text-muted">Auth</span>
							<span class="data text-xs">
								{#each ['spf', 'dkim', 'dmarc'] as k (k)}<span class="mr-3" style="color: {authColour(m.auth[k as 'spf'])}">{k.toUpperCase()} {m.auth[k as 'spf'] ?? 'n/a'}</span>{/each}
							</span>
						{/if}
					</header>
					{#if fixing === m.id}
						<form class="mt-3 flex flex-wrap items-end gap-2" onsubmit={(e) => { e.preventDefault(); void reclassify(m); }}>
							<label class="ui text-sm">Type
								<select class="field mt-1" bind:value={fixKind}>
									{#each ['human', 'auto_reply', 'bot', 'marketing', 'bounce'] as k (k)}<option value={k}>{REPLY_LABEL[k as 'human']}</option>{/each}
								</select>
							</label>
							<label class="ui grow text-sm">Why
								<input class="field mt-1" bind:value={fixReason} placeholder="That is Sam from our support team." />
							</label>
							<button class="btn">Save</button>
							<button type="button" class="btn btn-quiet" onclick={() => (fixing = null)}>Cancel</button>
						</form>
					{/if}
					<pre class="mt-4 mb-0 max-h-80 overflow-auto whitespace-pre-wrap break-words font-serif text-[0.95rem]">{m.body_text}</pre>
				</article>
			{/each}
		</section>
	{/if}
</section>

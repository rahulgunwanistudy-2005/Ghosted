<script lang="ts">
	import { api } from '#lib/api/client.ts';
	import type { ShopEvent, Verdict } from '#lib/api/types.ts';
	import DoorTimeline from '#lib/components/DoorTimeline.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import { DOOR_LABEL, DOOR_STATE_LABEL, REPLY_LABEL } from '#lib/doors.ts';
	import { simTime } from '#lib/format.ts';
	import { useShop } from '#lib/shop.svelte.ts';
	import { lanesFrom } from '#lib/timeline.ts';

	const store = useShop();
	const shop = $derived(store.shop!);
	let verdicts = $state<Verdict[]>([]);
	$effect(() => {
		if (shop.state === 'reported' || shop.state === 'closed') {
			api.verdicts(shop.id).then((v) => (verdicts = v)).catch(() => (verdicts = []));
		}
	});
	const chatTally = $derived.by(() => {
		const chat = verdicts.filter((v) => v.subject_type === 'chat_answer');
		return chat.length
			? { answers: chat.length, contradicted: chat.filter((v) => v.effective_verdict === 'contradicted').length }
			: null;
	});
	const lanes = $derived(
		lanesFrom(shop.doors, store.messages, (d) => `/shops/${shop.id}/doors/${d}`, chatTally)
	);
	const nowMinutes = $derived.by(() => {
		const now = store.simNow;
		if (now === null || !shop.knocked_at_sim) return null;
		return (now - Date.parse(shop.knocked_at_sim)) / 60000;
	});

	function describe(e: ShopEvent): string {
		const d = e.door ? DOOR_LABEL[e.door] : '';
		const data = e.data as Record<string, unknown>;
		switch (e.kind) {
			case 'shop.created': return 'Shop created.';
			case 'prepare.detected': return 'Doors detected on the site.';
			case 'prepare.ready': return `Read ${data.pages ?? '?'} pages and listed ${data.claims ?? '?'} facts.`;
			case 'shop.approved': return 'You approved the plan.';
			case 'shop.knocking': return 'Knocking on every approved door.';
			case 'knock.start': return `${d}: knocking${data.target ? ` (${data.target})` : ''}.`;
			case 'door.watching': return `${d}: knock delivered, watching for replies.`;
			case 'reply': return `${d}: ${REPLY_LABEL[(data.reply_kind as keyof typeof REPLY_LABEL) ?? 'unknown'] ?? 'reply'} received${data.subject ? `, "${data.subject}"` : ''}.`;
			case 'reply.reclassified': return `${d}: reply marked as ${String(data.reply_kind)} by ${String(data.by)}.`;
			case 'links.checked': return `${d}: links in the reply checked.`;
			case 'door.answered': return `${d}: answered.`;
			case 'door.ghosted': return `${d}: no reply within the watch window.`;
			case 'door.failed': return `${d}: could not be tested${data.error ? ` (${data.error})` : ''}.`;
			case 'shop.watching': return 'All knocks done. Watching.';
			case 'shop.adjudicating': return 'Checking answers against your confirmed facts.';
			case 'shop.adjudicated': return `${data.verdicts ?? ''} verdicts ready.`;
			case 'shop.reported': return `Report ready. Ghosting Score ${data.score}.`;
			case 'shop.report_updated': return `Report updated. Ghosting Score ${data.score}.`;
			case 'shop.closeout': return `Close-out notes: ${data.note ?? 'sent'}.`;
			default: return e.kind;
		}
	}
	const feed = $derived([...store.events].reverse().slice(0, 60));
</script>

<svelte:head><title>Live shop | Ghosted</title></svelte:head>

<section class="pt-10">
	{#if shop.state === 'draft'}
		<Notice tone="empty" title="The shop has not started">Approve the plan to start knocking.</Notice>
	{:else}
		<div class="flex flex-wrap items-baseline justify-between gap-4">
			<h2 class="m-0 text-3xl">{store.live ? 'Knocking and watching' : 'The 72 hours, door by door'}</h2>
			{#if store.simNow}
				<p class="ui m-0 text-sm text-muted">Simulated time <span class="data text-ink">{simTime(new Date(store.simNow).toISOString())}</span> Paris</p>
			{/if}
		</div>
		<div class="mt-8">
			<DoorTimeline {lanes} nowMinutes={store.live ? nowMinutes : null} caption="Square-root time scale from each door's knock, so a 2-minute auto-reply and a 30-hour reply both stay readable." />
		</div>

		<div class="mt-14 grid gap-12 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
			<section class="min-w-0">
				<h3 class="ui m-0 text-lg font-semibold">Doors</h3>
				<ul class="m-0 mt-3 list-none divide-y divide-rule border-y border-rule p-0">
					{#each shop.doors as d (d.id)}
						<li class="grid grid-cols-[7.5rem_minmax(0,1fr)] items-baseline gap-x-4 gap-y-1 py-3 sm:grid-cols-[9rem_minmax(0,1fr)_auto]">
							<a class="ui text-sm font-medium" href="/shops/{shop.id}/doors/{d.door}">{DOOR_LABEL[d.door]}</a>
							<span class="text-[0.95rem]" class:text-ghost={d.state === 'ghosted'} class:text-warn={d.state === 'blocked' || d.state === 'failed'}>
								{DOOR_STATE_LABEL[d.state] ?? d.state}{#if d.blocked_reason}: {d.blocked_reason}{/if}{#if d.error && d.state === 'failed'}: {d.error}{/if}
							</span>
							<span class="data hidden text-xs text-muted sm:inline">{d.window.replace('_', ' ')}</span>
						</li>
					{/each}
				</ul>
				{#if shop.state === 'reported' || shop.state === 'closed'}
					<a class="btn mt-6" href="/shops/{shop.id}/report">Read the report</a>
				{/if}
			</section>
			<section class="min-w-0" aria-live="polite">
				<h3 class="ui m-0 text-lg font-semibold">What happened</h3>
				{#if feed.length === 0}
					<p class="mt-3 text-muted">Events appear here as they happen.</p>
				{:else}
					<ol class="m-0 mt-3 list-none p-0">
						{#each feed as e (e.id)}
							<li class="grid grid-cols-[6.5rem_1fr] gap-3 border-b border-rule py-2 text-[0.95rem]">
								<span class="data text-xs leading-6 text-muted">{simTime(e.at_sim)}</span>
								<span class="[overflow-wrap:anywhere]" class:text-ghost={e.kind === "door.ghosted"}>{describe(e)}</span>
							</li>
						{/each}
					</ol>
				{/if}
			</section>
		</div>
	{/if}
</section>

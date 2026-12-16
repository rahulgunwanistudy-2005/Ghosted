<script lang="ts">
	import { goto } from '$app/navigation';
	import { ApiError, api } from '#lib/api/client.ts';
	import type { Claim } from '#lib/api/types.ts';
	import Notice from '#lib/components/Notice.svelte';
	import Skeleton from '#lib/components/Skeleton.svelte';
	import { host } from '#lib/format.ts';
	import { useShop } from '#lib/shop.svelte.ts';

	const store = useShop();
	let claims = $state<Claim[] | null>(null);
	let error = $state<ApiError | null>(null);
	let editing = $state<string | null>(null);
	let draft = $state('');
	let busy = $state<string | null>(null);
	let bulkArmed = $state<string | null>(null);
	let newText = $state('');
	let newTopic = $state('general');

	const locked = $derived(store.shop !== null && store.shop.state !== 'draft');

	async function load() {
		try {
			claims = await api.claims(store.id);
			error = null;
		} catch (e) {
			error = e as ApiError;
		}
	}
	$effect(() => {
		void load();
	});

	const groups = $derived.by(() => {
		// eslint-disable-next-line svelte/prefer-svelte-reactivity -- rebuilt on every derivation
		const m = new Map<string, Claim[]>();
		for (const c of claims ?? []) {
			const k = c.url || 'Added by you';
			m.set(k, [...(m.get(k) ?? []), c]);
		}
		return [...m.entries()];
	});
	const counts = $derived({
		proposed: (claims ?? []).filter((c) => c.status === 'proposed').length,
		confirmed: (claims ?? []).filter((c) => c.status === 'confirmed').length,
		rejected: (claims ?? []).filter((c) => c.status === 'rejected').length
	});

	async function decide(c: Claim, change: { status?: Claim['status']; text?: string }) {
		busy = c.id;
		try {
			const updated = await api.decideClaim(store.id, c.id, change);
			claims = (claims ?? []).map((x) => (x.id === c.id ? updated : x));
			editing = null;
		} catch (e) {
			error = e as ApiError;
		} finally {
			busy = null;
		}
	}

	async function bulk(url: string, items: Claim[]) {
		const ids = items.filter((c) => c.status === 'proposed').map((c) => c.id);
		if (!ids.length) return;
		busy = url;
		try {
			await api.bulkClaims(store.id, ids, 'confirmed');
			await load();
			bulkArmed = null;
		} catch (e) {
			error = e as ApiError;
		} finally {
			busy = null;
		}
	}

	async function add(e: SubmitEvent) {
		e.preventDefault();
		if (newText.trim().length < 3) return;
		try {
			const c = await api.addClaim(store.id, newText.trim(), newTopic);
			claims = [...(claims ?? []), c];
			newText = '';
		} catch (err) {
			error = err as ApiError;
		}
	}

	const statusColour: Record<Claim['status'], string> = {
		proposed: 'var(--muted)',
		confirmed: 'var(--human)',
		rejected: 'var(--rule-strong)'
	};
</script>

<svelte:head><title>Truth sheet | Ghosted</title></svelte:head>

<section class="pt-10">
	<div class="grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
		<div>
			<h2 class="m-0 text-3xl">Confirm what your site says</h2>
			<p class="prose-col mt-4">
				Ghosted read these statements from the site. Every chatbot answer and email reply is
				judged against the ones you confirm, so check them as you would check a contract: edit
				anything that is out of date, reject anything that is not a fact.
			</p>
		</div>
		<dl class="ui m-0 grid grid-cols-3 gap-4 self-end text-sm">
			<div><dt class="text-muted">To review</dt><dd class="data m-0 text-2xl">{counts.proposed}</dd></div>
			<div><dt class="text-muted">Confirmed</dt><dd class="data m-0 text-2xl text-human">{counts.confirmed}</dd></div>
			<div><dt class="text-muted">Rejected</dt><dd class="data m-0 text-2xl">{counts.rejected}</dd></div>
		</dl>
	</div>

	{#if store.shop?.prepare_status.problems?.length}
		<div class="mt-6 max-w-[48rem]">
			<Notice tone="blocked" title="Some pages could not be read fully">
				<ul class="m-0 pl-5">{#each store.shop.prepare_status.problems as p (p)}<li>{p}</li>{/each}</ul>
			</Notice>
		</div>
	{/if}
	{#if error}<div class="mt-6 max-w-[48rem]"><Notice tone="error" title="That did not save">{error.message}</Notice></div>{/if}
	{#if locked}<div class="mt-6 max-w-[48rem]"><Notice title="The plan is approved, so the truth sheet is locked">It is shown here as it was used.</Notice></div>{/if}

	{#if claims === null}
		<div class="mt-10"><Skeleton lines={8} label="Loading claims" /></div>
	{:else if claims.length === 0}
		<div class="mt-10 max-w-[48rem]">
			<Notice tone="empty" title="No facts found on the pages Ghosted read">
				Add the facts a buyer asks about below (prices, plans, security, support hours). The chat
				widget is judged only against facts you confirm.
			</Notice>
		</div>
	{:else}
		{#each groups as [url, items] (url)}
			{@const open = items.filter((c) => c.status === 'proposed').length}
			<section class="mt-12">
				<div class="flex flex-wrap items-baseline justify-between gap-3 border-b border-ink pb-2">
					<h3 class="data m-0 text-base font-medium" style="font-family: var(--font-mono)">
						{url.startsWith('http') ? host(url) : url}
					</h3>
					{#if open > 1 && !locked}
						{#if bulkArmed === url}
							<span class="ui flex items-center gap-3 text-sm">
								<span>Confirm all {open} unreviewed on this page?</span>
								<button class="btn" disabled={busy === url} onclick={() => bulk(url, items)}>Yes, I've read them</button>
								<button class="btn btn-quiet" onclick={() => (bulkArmed = null)}>Cancel</button>
							</span>
						{:else}
							<button class="ui text-sm underline" onclick={() => (bulkArmed = url)}>Confirm all {open} on this page</button>
						{/if}
					{/if}
				</div>
				<ul class="m-0 list-none divide-y divide-rule p-0">
					{#each items as c (c.id)}
						<li class="grid gap-3 py-5 md:grid-cols-[minmax(0,1fr)_auto] md:gap-8" class:opacity-60={c.status === 'rejected'}>
							<div>
								{#if editing === c.id}
									<label class="sr-only" for="edit-{c.id}">Edit the claim</label>
									<textarea id="edit-{c.id}" class="field min-h-[4.5rem]" bind:value={draft}></textarea>
									<div class="mt-2 flex gap-2">
										<button class="btn" disabled={busy === c.id || draft.trim().length < 3} onclick={() => decide(c, { text: draft.trim(), status: 'confirmed' })}>Save and confirm</button>
										<button class="btn btn-quiet" onclick={() => (editing = null)}>Cancel</button>
									</div>
								{:else}
									<p class="m-0 text-md" class:line-through={c.status === 'rejected'}>{c.text}</p>
								{/if}
								<blockquote class="m-0 mt-2 border-l-2 border-rule pl-3 text-[0.95rem] text-muted">
									{c.quote}
								</blockquote>
								<p class="ui m-0 mt-2 text-xs text-muted">
									<span style="color: {statusColour[c.status]}" class="font-medium">{c.status === 'proposed' ? 'Not reviewed' : c.status === 'confirmed' ? 'Confirmed' : 'Rejected'}</span>{#if c.edited}, edited by you{/if}. Topic: {c.topic.replace('_', ' ')}.
									{#if c.url.startsWith('http')}<a href={c.url} target="_blank" rel="noopener noreferrer">Open the page</a>{/if}
								</p>
							</div>
							{#if !locked && editing !== c.id}
								<div class="ui flex items-start gap-2">
									{#if c.status !== 'confirmed'}
										<button class="btn" disabled={busy === c.id} onclick={() => decide(c, { status: 'confirmed' })}>Confirm</button>
									{/if}
									<button class="btn btn-quiet" onclick={() => { editing = c.id; draft = c.text; }}>Edit</button>
									{#if c.status !== 'rejected'}
										<button class="btn btn-quiet" disabled={busy === c.id} onclick={() => decide(c, { status: 'rejected' })}>Reject</button>
									{:else}
										<button class="btn btn-quiet" disabled={busy === c.id} onclick={() => decide(c, { status: 'proposed' })}>Undo</button>
									{/if}
								</div>
							{/if}
						</li>
					{/each}
				</ul>
			</section>
		{/each}
	{/if}

	{#if !locked && claims !== null}
		<form class="mt-12 max-w-[48rem] border-t border-rule pt-8" onsubmit={add}>
			<h3 class="ui m-0 text-base font-semibold">Add a fact Ghosted missed</h3>
			<div class="mt-3 grid gap-3 sm:grid-cols-[minmax(0,1fr)_11rem]">
				<label class="sr-only" for="new-claim">Fact</label>
				<input id="new-claim" class="field" placeholder="Support replies within 4 business hours." bind:value={newText} />
				<label class="sr-only" for="new-topic">Topic</label>
				<select id="new-topic" class="field" bind:value={newTopic}>
					{#each ['general', 'pricing', 'plans', 'security', 'integrations', 'trial', 'refunds', 'contract', 'data_location', 'support'] as t (t)}
						<option value={t}>{t.replace('_', ' ')}</option>
					{/each}
				</select>
			</div>
			<button class="btn btn-quiet mt-3" type="submit" disabled={newText.trim().length < 3}>Add fact</button>
		</form>

		<div class="mt-12 flex flex-wrap items-center gap-4 border-t border-ink pt-6">
			<button class="btn" disabled={counts.proposed > 0} onclick={() => goto(`/shops/${store.id}/plan`)}>Continue to the plan</button>
			<p class="hint m-0">
				{counts.proposed > 0
					? `Review the ${counts.proposed} remaining fact${counts.proposed === 1 ? '' : 's'} first.`
					: `${counts.confirmed} confirmed facts will be used to check answers.`}
			</p>
		</div>
	{/if}
</section>

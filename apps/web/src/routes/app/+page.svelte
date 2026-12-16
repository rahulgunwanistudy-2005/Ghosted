<script lang="ts">
	import { goto } from '$app/navigation';
	import { ApiError, api } from '#lib/api/client.ts';
	import type { DomainRecord, Me, ShopSummary } from '#lib/api/types.ts';
	import Notice from '#lib/components/Notice.svelte';
	import Skeleton from '#lib/components/Skeleton.svelte';
	import { SHOP_STATE_LABEL } from '#lib/doors.ts';
	import { date } from '#lib/format.ts';

	let me = $state<Me | null>(null);
	let domains = $state<DomainRecord[] | null>(null);
	let shops = $state<ShopSummary[]>([]);
	let error = $state<ApiError | null>(null);
	let name = $state('');

	async function load() {
		try {
			me = await api.me();
			[domains, shops] = await Promise.all([api.domains(), api.shops()]);
		} catch (e) {
			error = e as ApiError;
			if (error.status === 401) void goto('/signin', { replaceState: true });
		}
	}
	$effect(() => {
		void load();
	});

	async function add(e: SubmitEvent) {
		e.preventDefault();
		try {
			const d = await api.addDomain(name.trim());
			await goto(`/app/domains/${d.id}`);
		} catch (err) {
			error = err as ApiError;
		}
	}
	async function logout() {
		await api.logout().catch(() => null);
		await goto('/');
	}
</script>

<svelte:head><title>Your domains | Ghosted</title></svelte:head>

<section class="pt-14">
	{#if error && error.status !== 401 && !domains}
		<Notice tone={error.offline ? 'offline' : 'error'} title="Your account could not be loaded">{error.message}</Notice>
	{:else if !domains}
		<Skeleton lines={5} label="Loading your domains" />
	{:else}
		<div class="flex flex-wrap items-baseline justify-between gap-4">
			<h1 class="m-0 text-4xl">Your domains</h1>
			<p class="ui m-0 text-sm text-muted">{me?.email} <button class="ml-3 underline" onclick={logout}>Sign out</button></p>
		</div>
		{#if domains.length === 0}
			<div class="mt-8 max-w-[44rem]"><Notice tone="empty" title="No domains yet">Add a domain you own. You will prove ownership with a DNS record or a file, and confirm your team knows test shops happen.</Notice></div>
		{:else}
			<ul class="m-0 mt-8 list-none divide-y divide-rule border-y border-rule p-0">
				{#each domains as d (d.id)}
					<li class="grid grid-cols-[1fr_auto] items-baseline gap-4 py-4">
						<a class="data text-md" href="/app/domains/{d.id}">{d.domain}</a>
						<span class="ui text-sm" class:text-human={d.status === 'verified'} class:text-warn={d.status !== 'verified'}>{d.status === 'verified' ? `Verified by ${d.method}` : d.status === 'lapsed' ? 'Proof removed: re-verify' : 'Not verified yet'}</span>
					</li>
				{/each}
			</ul>
		{/if}
		<form class="mt-8 flex max-w-[32rem] gap-2" onsubmit={add}>
			<label class="sr-only" for="nd">Domain</label>
			<input id="nd" class="field data" placeholder="yourcompany.com" bind:value={name} />
			<button class="btn" disabled={name.trim().length < 3}>Add domain</button>
		</form>
		{#if error && domains}<div class="mt-4 max-w-[32rem]"><Notice tone="error" title="Not added">{error.message}</Notice></div>{/if}

		{#if shops.length}
			<h2 class="mt-14 text-2xl">Shops</h2>
			<table class="mt-3 w-full border-collapse text-left">
				<thead class="ui text-sm text-muted"><tr class="border-b border-ink"><th class="py-2 font-medium">Domain</th><th class="py-2 font-medium">Started</th><th class="py-2 font-medium">State</th><th class="py-2 text-right font-medium">Score</th></tr></thead>
				<tbody class="divide-y divide-rule">
					{#each shops as s (s.id)}
						<tr><td class="data py-2"><a href="/shops/{s.id}">{s.domain}</a>{s.mode === 'lab' ? ' (Lab)' : ''}</td><td class="py-2">{date(s.created_at)}</td><td class="py-2">{SHOP_STATE_LABEL[s.state] ?? s.state}</td><td class="data py-2 text-right">{s.ghosting_score ?? '—'}</td></tr>
					{/each}
				</tbody>
			</table>
		{/if}
	{/if}
</section>

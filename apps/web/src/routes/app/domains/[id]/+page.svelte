<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { ApiError, api } from '#lib/api/client.ts';
	import type { DomainRecord } from '#lib/api/types.ts';
	import Notice from '#lib/components/Notice.svelte';
	import Skeleton from '#lib/components/Skeleton.svelte';
	import { date } from '#lib/format.ts';

	const id = $derived(page.params.id ?? '');
	let d = $state<DomainRecord | null>(null);
	let error = $state<ApiError | null>(null);
	let checking = $state(false);
	let told = $state(false);

	async function load() {
		try {
			d = (await api.domains()).find((x) => x.id === id) ?? null;
			if (!d) error = new ApiError(404, 'No such domain on your account.');
		} catch (e) {
			error = e as ApiError;
		}
	}
	$effect(() => {
		void id;
		void load();
	});

	async function act(fn: () => Promise<DomainRecord>) {
		error = null;
		try {
			d = await fn();
		} catch (e) {
			error = e as ApiError;
		}
	}
	async function verify() {
		checking = true;
		await act(() => api.verifyDomain(id));
		checking = false;
	}
	async function start() {
		try {
			const { id: shopId } = await api.startRealShop(id);
			await goto(`/shops/${shopId}`);
		} catch (e) {
			error = e as ApiError;
		}
	}
</script>

<svelte:head><title>{d?.domain ?? 'Domain'} | Ghosted</title></svelte:head>

<section class="max-w-[52rem] pt-14">
	<p class="ui m-0 text-sm"><a href="/app">Your domains</a></p>
	{#if !d && !error}<div class="mt-6"><Skeleton lines={6} /></div>
	{:else if d}
		<h1 class="data mt-2 mb-0 text-3xl font-medium" style="font-family: var(--font-mono)">{d.domain}</h1>

		<ol class="m-0 mt-10 list-none p-0">
			<li class="border-t border-ink py-6">
				<h2 class="ui m-0 text-lg font-semibold"><span class="data mr-2 text-sm text-muted">1</span>Prove you own it</h2>
				{#if d.status === 'verified'}
					<p class="mt-2 text-human">Verified by {d.method === 'dns' ? 'DNS record' : 'file'} on {date(d.verified_at)}. Ghosted re-checks this before every knock.</p>
				{:else}
					<p class="mt-2">Add either of these, then check. {d.status === 'lapsed' ? 'Your earlier proof is gone, so real shops are paused.' : ''}</p>
					<p class="ui mt-4 mb-1 text-sm font-medium">A DNS TXT record on {d.domain} (or _ghosted.{d.domain})</p>
					<pre class="panel data m-0 overflow-auto p-3 text-sm">{d.txt_record}</pre>
					<p class="ui mt-4 mb-1 text-sm font-medium">Or a file at <span class="data">{d.well_known_url}</span> containing</p>
					<pre class="panel data m-0 overflow-auto p-3 text-sm">{d.verification_token}</pre>
					<button class="btn mt-4" onclick={verify} disabled={checking}>{checking ? 'Checking' : 'Check now'}</button>
					{#if d.last_checked_at}<p class="hint mt-2">Last checked {date(d.last_checked_at)}. DNS can take a few minutes to appear.</p>{/if}
				{/if}
			</li>
			<li class="border-t border-ink py-6">
				<h2 class="ui m-0 text-lg font-semibold"><span class="data mr-2 text-sm text-muted">2</span>Tell your team</h2>
				{#if d.team_notice_acked}
					<p class="mt-2 text-human">Done. Your team knows test shops happen.</p>
				{:else}
					<p class="mt-2">Tell the people who answer your inboxes and chat that a mystery-shopper test may arrive in the coming week from a buyer named Maya at Fernhollow Analytics. They should answer as they would answer anyone; the test ends with a note saying so.</p>
					<label class="mt-4 flex items-start gap-3"><input type="checkbox" class="mt-1.5" bind:checked={told} /> I have told them.</label>
					<button class="btn mt-4" disabled={!told} onclick={() => act(() => api.teamNotice(id, '1'))}>Confirm</button>
				{/if}
			</li>
			<li class="border-t border-ink py-6">
				<h2 class="ui m-0 text-lg font-semibold"><span class="data mr-2 text-sm text-muted">3</span>Start a shop</h2>
				<p class="mt-2">Ghosted reads your site first; you then confirm your facts, enter your funnel numbers and predictions, and approve the plan before anything is sent. One real shop per domain every 7 days.</p>
				<button class="btn mt-4" disabled={d.status !== 'verified' || !d.team_notice_acked} onclick={start}>Prepare a shop</button>
				{#if d.last_shop_at}<p class="hint mt-2">Last shop {date(d.last_shop_at)}.</p>{/if}
			</li>
			<li class="border-t border-rule py-6">
				<label class="flex items-start gap-3">
					<input type="checkbox" class="mt-1.5" checked={d.cohort_consent} onchange={(e) => act(() => api.cohortConsent(id, (e.currentTarget as HTMLInputElement).checked))} />
					<span>Include this domain's anonymised scores in cohort comparisons. You can withdraw at any time.</span>
				</label>
			</li>
		</ol>
	{/if}
	{#if error}<div class="mt-6"><Notice tone={error.offline ? 'offline' : error.status === 404 ? 'empty' : 'error'} title={error.status === 429 ? 'Too soon for another shop' : 'That did not work'}>{error.message}</Notice></div>{/if}
</section>

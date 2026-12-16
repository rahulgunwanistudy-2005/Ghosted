<script lang="ts">
	import { page } from '$app/state';
	import Notice from '#lib/components/Notice.svelte';
	import Skeleton from '#lib/components/Skeleton.svelte';
	import { SHOP_STATE_LABEL } from '#lib/doors.ts';
	import { ShopStore, provideShop } from '#lib/shop.svelte.ts';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
	const store = new ShopStore(page.params.id ?? '');
	provideShop(store);
	$effect(() => store.start());

	const shop = $derived(store.shop);
	const base = $derived(`/shops/${store.id}`);
	const reported = $derived(shop?.state === 'reported' || shop?.state === 'closed');
	const started = $derived(shop !== null && shop.state !== 'draft');
	const steps = $derived([
		{ href: `${base}/truth`, label: 'Truth sheet', on: shop?.prepare_status.stage === 'ready' || started },
		{ href: `${base}/plan`, label: 'Plan', on: shop?.prepare_status.stage === 'ready' || started },
		{ href: `${base}/live`, label: 'Live shop', on: started },
		{ href: `${base}/report`, label: 'Report', on: reported }
	]);
</script>

{#if store.error && !shop}
	<div class="max-w-[40rem] pt-14">
		<Notice
			tone={store.error.offline ? 'offline' : 'error'}
			title={store.error.status === 404 ? 'No such shop' : 'This shop could not be loaded'}
		>
			{store.error.status === 404
				? 'The link may be wrong, or the shop belongs to another account.'
				: store.error.message}
			{#snippet action()}<button class="btn btn-quiet" onclick={() => store.load()}>Try again</button>{/snippet}
		</Notice>
	</div>
{:else if !shop}
	<div class="pt-14"><Skeleton lines={5} label="Loading the shop" /></div>
{:else}
	<div class="border-b border-rule pt-10 pb-5">
		<div class="flex flex-wrap items-baseline justify-between gap-x-8 gap-y-2">
			<h1 class="data m-0 text-xl font-medium tracking-normal sm:text-2xl" style="font-family: var(--font-mono)">
				{shop.domain}
			</h1>
			<p class="ui m-0 text-sm text-muted">
				{#if shop.mode === 'lab'}Lab shop, fictional company, clock compressed {Math.round(shop.compression)}×.
				{:else}Real shop on a verified domain.{/if}
				<span class="font-medium text-ink">{store.preparing ? "Reading the site" : (SHOP_STATE_LABEL[shop.state] ?? shop.state)}</span>
				{#if store.connection === 'offline'}<span class="text-warn"> Offline: updates paused.</span>{/if}
			</p>
		</div>
		<nav aria-label="Shop steps" class="ui mt-5 text-sm">
			<ol class="m-0 flex list-none flex-wrap gap-x-7 gap-y-2 p-0">
				{#each steps as s, i (s.href)}
					<li class="flex items-baseline gap-2">
						<span class="data text-xs text-muted">{i + 1}</span>
						{#if s.on}
							<a
								href={s.href}
								aria-current={page.url.pathname.startsWith(s.href) ? 'page' : undefined}
								class={page.url.pathname.startsWith(s.href)
									? 'font-semibold underline decoration-2 underline-offset-[6px]'
									: 'no-underline hover:underline'}>{s.label}</a
							>
						{:else}
							<span class="text-muted">{s.label}</span>
						{/if}
					</li>
				{/each}
			</ol>
		</nav>
	</div>

	{#if shop.state === 'failed'}
		<div class="mt-8 max-w-[44rem]">
			<Notice tone="error" title="This shop stopped">
				{shop.failure_reason ?? 'Ghosted stopped the shop before it finished.'}
			</Notice>
		</div>
	{/if}

	{@render children()}
{/if}

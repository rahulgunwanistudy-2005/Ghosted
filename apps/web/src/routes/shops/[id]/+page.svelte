<script lang="ts">
	import { goto } from '$app/navigation';
	import Notice from '#lib/components/Notice.svelte';
	import Skeleton from '#lib/components/Skeleton.svelte';
	import { useShop } from '#lib/shop.svelte.ts';

	const store = useShop();

	$effect(() => {
		const s = store.shop;
		if (!s) return;
		const base = `/shops/${s.id}`;
		if (s.state === 'reported' || s.state === 'closed') void goto(`${base}/report`, { replaceState: true });
		else if (s.state !== 'draft' && s.state !== 'failed') void goto(`${base}/live`, { replaceState: true });
		else if (s.prepare_status.stage === 'ready')
			void goto(`${base}/${(s.claims.proposed ?? 0) > 0 ? 'truth' : 'plan'}`, { replaceState: true });
	});

	const stage = $derived(store.shop?.prepare_status.stage);
</script>

<svelte:head><title>Preparing the shop | Ghosted</title></svelte:head>

<section class="max-w-[44rem] pt-10">
	{#if stage === 'failed'}
		<Notice tone="error" title="Ghosted could not read the site">
			{store.shop?.prepare_status.error ?? 'The pages could not be fetched.'}
		</Notice>
	{:else}
		<h2 class="m-0 text-2xl">Reading the site</h2>
		<p class="mt-3 text-muted">
			Ghosted is reading the public pages, finding the doors a buyer can knock on, and listing
			the facts the site states about pricing, plans, security and support. You will confirm
			each fact before anything is judged against it.
		</p>
		<div class="mt-8"><Skeleton lines={6} label="Reading the site" /></div>
	{/if}
</section>

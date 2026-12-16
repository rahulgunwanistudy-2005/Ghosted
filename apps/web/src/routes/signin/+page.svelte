<script lang="ts">
	import { page } from '$app/state';
	import { ApiError, api } from '#lib/api/client.ts';
	import Notice from '#lib/components/Notice.svelte';

	let email = $state('');
	let sent = $state(false);
	let devLink = $state<string | null>(null);
	let error = $state<ApiError | null>(null);
	let busy = $state(false);
	const expired = $derived(page.url.searchParams.get('error') === 'expired');

	async function send(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = null;
		try {
			const r = await api.magicLink(email.trim());
			sent = r.sent;
			devLink = r.dev_link;
		} catch (err) {
			error = err as ApiError;
		} finally {
			busy = false;
		}
	}
</script>

<svelte:head><title>Sign in | Ghosted</title></svelte:head>

<section class="max-w-[30rem] pt-14">
	<h1 class="m-0 text-4xl">Sign in</h1>
	<p class="mt-4">Real shops are for domains you own. We email you a sign-in link; there is no password.</p>
	{#if expired}<div class="mt-6"><Notice tone="error" title="That link has expired or was already used">Ask for a new one below.</Notice></div>{/if}
	{#if sent}
		<div class="mt-8"><Notice title="Check your inbox">The link works once and expires in 15 minutes.</Notice></div>
		{#if devLink}<p class="hint mt-4">Development mode: <a href={devLink}>open the sign-in link</a>.</p>{/if}
	{:else}
		<form class="mt-8" onsubmit={send}>
			<label class="label" for="email">Work email</label>
			<input id="email" type="email" autocomplete="email" required class="field mt-2" bind:value={email} />
			<button class="btn mt-4" disabled={busy || !email.includes('@')}>{busy ? 'Sending' : 'Email me a sign-in link'}</button>
		</form>
		{#if error}<div class="mt-6"><Notice tone={error.offline ? 'offline' : 'error'} title="The link was not sent">{error.message}</Notice></div>{/if}
	{/if}
</section>

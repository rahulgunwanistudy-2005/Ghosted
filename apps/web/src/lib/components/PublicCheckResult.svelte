<script lang="ts">
	import type { PublicCheck } from '#lib/api/types.ts';
	import { DOOR_LABEL, DOOR_ORDER } from '#lib/doors.ts';
	import { date, host } from '#lib/format.ts';

	let { check }: { check: PublicCheck } = $props();
	const r = $derived(check.result);
	const doors = $derived(
		DOOR_ORDER.map((d) => r.doors.find((x) => x.door === d)).filter((d) => d !== undefined)
	);
	const good = new Set(['ok', 'strict', 'enforced']);
	const found = $derived(doors.filter((d) => d.found).length);
	const dnsIssues = $derived(r.dns.filter((f) => !good.has(f.verdict)).length);
</script>

<section aria-labelledby="pc-title" class="mt-10">
	<div class="flex flex-wrap items-baseline justify-between gap-3">
		<h2 id="pc-title" class="m-0 text-2xl">{r.domain}</h2>
		{#if check.cached}<p class="hint m-0">Cached result; the next fresh look is possible after {date(check.next_fresh_check_at)}.</p>{/if}
	</div>

	<p class="prose-col mt-3 text-md">
		A buyer can knock on <span class="data">{found}</span> of <span class="data">5</span> doors
		here. Whether anyone answers is the part this cannot tell you: nobody was contacted. A full
		shop sends the buyer through each door and watches for 72 hours.
	</p>

	<div class="mt-8 max-w-[48rem]">
		<div>
			<h3 class="ui m-0 text-base font-semibold">The doors a buyer would find</h3>
			<ul class="m-0 mt-3 list-none divide-y divide-rule border-y border-rule p-0">
				{#each doors as d (d.door)}
					<li class="grid grid-cols-[9rem_1fr] gap-4 py-3">
						<span class="ui text-sm font-medium" class:text-muted={!d.found}>{DOOR_LABEL[d.door]}</span>
						<span class="text-[0.95rem]">
							{#if d.blocked_reason}<span class="ui text-sm text-warn">Blocked, a buyer cannot get through: {d.blocked_reason}.</span>
							{/if}
							<span class:text-muted={!d.found}>{d.detail}</span>
							{#if d.vendor}<span class="ui block text-xs text-muted">Detected: {d.vendor}</span>{/if}
							{#if d.found && d.url}<span class="data block truncate text-xs text-muted">{host(d.url)}</span>{/if}
						</span>
					</li>
				{/each}
			</ul>
		</div>

		<details class="mt-10 border-t border-rule pt-4">
			<summary class="ui cursor-pointer text-base font-semibold">Technical details: email authentication{#if dnsIssues} ({dnsIssues} record{dnsIssues === 1 ? '' : 's'} that can send your replies to spam){/if}</summary>
			<table class="mt-3 w-full border-collapse border-y border-rule text-left">
				<thead class="sr-only"><tr><th>Record</th><th>Finding</th></tr></thead>
				<tbody class="divide-y divide-rule">
					{#each r.dns as f (f.record)}
						<tr class="align-top">
							<th scope="row" class="ui w-[5.5rem] py-3 text-sm font-medium">{f.record}</th>
							<td class="py-3 text-[0.95rem]">
								<span class="ui text-sm font-medium" style="color: {good.has(f.verdict) ? 'var(--human)' : 'var(--warn)'}"
									>{f.verdict}</span
								>
								<span class="block">{f.detail}</span>
								{#if f.value}<span class="data block break-all text-xs text-muted">{f.value}</span>{/if}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
			<p class="hint mt-3">Read {r.pages_fetched.length} public page{r.pages_fetched.length === 1 ? '' : 's'} on {date(r.checked_at)}.</p>
		</details>
	</div>

	{#if r.friction.length}
		<h3 class="ui mt-10 text-base font-semibold">Friction a buyer will meet</h3>
		<ul class="prose-col mt-2 pl-5">
			{#each r.friction as f (f.code)}<li>{f.detail}</li>{/each}
		</ul>
	{/if}

	{#if r.coverage_gaps.length}
		<h3 class="ui mt-10 text-base font-semibold">What this could not see</h3>
		<ul class="prose-col mt-2 pl-5 text-muted">
			{#each r.coverage_gaps as g (g)}<li>{g}</li>{/each}
		</ul>
	{/if}
</section>

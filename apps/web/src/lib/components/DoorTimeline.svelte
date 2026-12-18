<script lang="ts">
	import { DOOR_LABEL, REPLY_LABEL } from '#lib/doors.ts';
	import { minutes } from '#lib/format.ts';
	import { TICKS, WINDOW_MIN, scale, type TimelineLane } from '#lib/timeline.ts';
	import ReplyGlyph from './ReplyGlyph.svelte';

	let {
		lanes,
		nowMinutes = null,
		caption = null
	}: { lanes: TimelineLane[]; nowMinutes?: number | null; caption?: string | null } = $props();

	let width = $state(960);
	const narrow = $derived(width < 640);
	const labelW = $derived(narrow ? 0 : 148);
	const rightPad = $derived(narrow ? 16 : 150);
	const track = $derived(Math.max(120, width - labelW - rightPad - 8));
	const laneH = $derived(narrow ? 60 : 52);
	const top = 28;
	const height = $derived(top + lanes.length * laneH + 8);
	const xOf = (m: number) => labelW + 8 + scale(m) * track;
	const live = $derived(nowMinutes !== null && nowMinutes < WINDOW_MIN);
	const laneY = (i: number) => top + i * laneH + (narrow ? 38 : laneH / 2);

	const visibleTicks = $derived(narrow ? TICKS.filter((t) => [0, 60, 1440, 4320].includes(t.at)) : TICKS);

	function laneEnd(lane: TimelineLane): number {
		if (lane.state === 'ghosted') return WINDOW_MIN;
		if (lane.marks.length) return lane.marks[0].at;
		// A door that answered on the spot (the chat widget) has nothing left to wait for.
		if (lane.state === 'answered' || lane.summary) return 0;
		if (nowMinutes !== null) return Math.min(nowMinutes, WINDOW_MIN);
		return 0;
	}

	const kindsShown = $derived(
		[...new Set(lanes.flatMap((l) => l.marks.map((m) => m.kind)))].sort()
	);
</script>

<figure class="m-0 min-w-0">
	<div class="ui mb-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted" aria-hidden="true">
		<span class="inline-flex items-center gap-1.5">
			<svg width="12" height="12" viewBox="-6 -6 12 12"><ReplyGlyph kind="knock" r={4.5} /></svg>
			Knock
		</span>
		{#each kindsShown as k (k)}
			<span class="inline-flex items-center gap-1.5">
				<svg width="12" height="12" viewBox="-6 -6 12 12"><ReplyGlyph kind={k} r={4.5} /></svg>
				{REPLY_LABEL[k]}
			</span>
		{/each}
		<span class="inline-flex items-center gap-1.5">
			<svg width="22" height="4"><line x1="0" y1="2" x2="22" y2="2" stroke="var(--ghost)" stroke-width="2" stroke-dasharray="4 3" /></svg>
			No reply
		</span>
	</div>

	<div bind:clientWidth={width} class="relative w-full min-w-0 overflow-hidden">
		<svg
			{width}
			{height}
			viewBox="0 0 {width} {height}"
			role="img"
			aria-label="Door timeline: when each door replied after the knock"
			class="block overflow-visible"
		>
			<defs>
				<linearGradient id="fade" gradientUnits="userSpaceOnUse" x1={xOf(0)} x2={xOf(WINDOW_MIN)} y1="0" y2="0">
					<stop offset="0" stop-color="var(--ghost)" stop-opacity="1" />
					<stop offset="1" stop-color="var(--ghost)" stop-opacity="0.15" />
				</linearGradient>
			</defs>

			{#each visibleTicks as t (t.at)}
				<line
					x1={xOf(t.at)}
					x2={xOf(t.at)}
					y1={top - 6}
					y2={height - 4}
					stroke="var(--rule)"
					stroke-width="1"
				/>
				<text
					x={xOf(t.at)}
					y={top - 12}
					text-anchor={t.at === 0 ? 'start' : t.at === 4320 ? 'end' : 'middle'}
					class="data"
					font-size="11"
					fill="var(--muted)">{t.label}</text
				>
			{/each}

			{#each lanes as lane, i (lane.door)}
				{@const y = laneY(i)}
				{@const end = laneEnd(lane)}
				<g>
					{#if narrow}
						<text x="0" y={top + i * laneH + 16} class="ui" font-size="13" font-weight="500" fill="var(--ink)"
							>{DOOR_LABEL[lane.door]}</text
						>
						<text
							x={width}
							y={top + i * laneH + 16}
							text-anchor="end"
							class="data"
							font-size="11"
							fill={lane.state === 'ghosted' || lane.contradicted ? 'var(--ghost)' : 'var(--muted)'}
						>
							{#if lane.state === 'ghosted'}No reply after 72 h
							{:else if lane.summary}{lane.summary}
							{:else if lane.marks.length}first reply {minutes(lane.marks[0].at)}
							{/if}
						</text>
					{:else}
						<text x="0" y={y + 4} class="ui" font-size="14" font-weight="500" fill="var(--ink)"
							>{DOOR_LABEL[lane.door]}</text
						>
					{/if}

					{#if lane.note && !lane.knocked}
						<text x={xOf(0)} y={y + 4} class="ui" font-size="12" fill="var(--warn)">{lane.note}</text>
					{:else if lane.knocked}
						{#if lane.state === 'ghosted'}
							<line
								x1={xOf(0)}
								x2={xOf(WINDOW_MIN)}
								y1={y}
								y2={y}
								stroke="url(#fade)"
								stroke-width="2"
								stroke-dasharray="5 4"
							/>
						{:else if lane.marks.length}
							<line x1={xOf(0)} x2={xOf(end)} y1={y} y2={y} stroke="var(--rule-strong)" stroke-width="1.5" />
							{#if lane.marks.length > 1}
								<line
									x1={xOf(end)}
									x2={xOf(lane.marks[lane.marks.length - 1].at)}
									y1={y}
									y2={y}
									stroke="var(--rule)"
									stroke-width="1"
								/>
							{/if}
						{:else if end > 0}
							<line
								x1={xOf(0)}
								x2={xOf(end)}
								y1={y}
								y2={y}
								stroke="var(--muted)"
								stroke-width="1.5"
								stroke-dasharray="2 4"
							/>
						{/if}
						<ReplyGlyph kind="knock" x={xOf(0)} {y} r={4.5} />
						{#each lane.marks as m, j (j)}
							<g class="mark">
								<title>{REPLY_LABEL[m.kind]} after {minutes(m.at)}: {m.label}</title>
								<ReplyGlyph kind={m.kind} x={xOf(m.at)} {y} r={5.5} />
							</g>
						{/each}
						{#if lane.summary && !narrow}
							<text
								x={xOf(0) + 14}
								y={y + 4}
								class="ui"
								font-size="12"
								fill={lane.contradicted ? 'var(--ghost)' : 'var(--muted)'}>{lane.summary}</text
							>
						{/if}
						{#if lane.note}
							<text x={xOf(0) + 12} y={y - 9} class="ui" font-size="11" fill="var(--warn)">{lane.note}</text>
						{/if}
					{/if}

					{#if !narrow}
						<text
							x={width}
							y={y + 4}
							text-anchor="end"
							class="data"
							font-size="12"
							fill={lane.state === 'ghosted' || lane.contradicted ? 'var(--ghost)' : 'var(--muted)'}
						>
							{#if lane.state === 'ghosted'}No reply after 72 h
							{:else if lane.summary}{lane.contradicted ? 'wrong answers' : 'accurate'}
							{:else if lane.marks.length}{minutes(lane.marks[0].at)}
							{:else if lane.state === 'answered'}answered
							{:else if lane.state === 'blocked'}not tested
							{:else if lane.knocked && nowMinutes !== null}waiting
							{/if}
						</text>
					{/if}
				</g>
			{/each}

			{#if live && nowMinutes !== null}
				<g class="now" style="transform: translateX({xOf(nowMinutes)}px)">
					<line x1="0" x2="0" y1={top - 4} y2={height - 4} stroke="var(--ink)" stroke-width="1" />
					<rect x="-15" y={height - 16} width="30" height="14" fill="var(--ink)" />
					<text x="0" y={height - 5.5} text-anchor="middle" class="data" font-size="10" fill="var(--paper)">now</text>
				</g>
			{/if}
		</svg>
	</div>

	<div class="sr-only">
	<table>
		<caption>Door timeline</caption>
		<thead><tr><th>Door</th><th>Outcome</th><th>First reply</th></tr></thead>
		<tbody>
			{#each lanes as lane (lane.door)}
				<tr>
					<td>{DOOR_LABEL[lane.door]}</td>
					<td>{lane.state}{lane.note ? `: ${lane.note}` : ''}{lane.summary ? `: ${lane.summary}` : ''}</td>
					<td>
						{lane.marks.length ? `${REPLY_LABEL[lane.marks[0].kind]} after ${minutes(lane.marks[0].at)}` : 'none'}
					</td>
				</tr>
			{/each}
		</tbody>
	</table>
	</div>

	{#if caption}
		<figcaption class="hint mt-3">{caption}</figcaption>
	{/if}
</figure>

<style>
	.now {
		transition: transform 900ms linear;
	}
	.mark {
		animation: arrive 500ms ease-out;
	}
	@keyframes arrive {
		from {
			opacity: 0;
		}
	}
</style>

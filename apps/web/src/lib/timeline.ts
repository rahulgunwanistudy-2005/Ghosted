import type { Door, DoorRun, Message, ReplyKind } from './api/types';
import { DOOR_ORDER } from './doors';

export interface TimelineMark {
	at: number; // minutes after the door's knock
	kind: ReplyKind;
	label: string;
	href?: string;
}

export interface TimelineLane {
	door: Door;
	state: DoorRun['state'];
	knocked: boolean;
	marks: TimelineMark[];
	note: string | null;
	summary: string | null;
	contradicted: boolean;
	href?: string;
}

export const WINDOW_MIN = 72 * 60;

/** Square-root scale: a 2-minute auto-reply and a 30-hour human reply both stay readable. */
export function scale(minutes: number, windowMin = WINDOW_MIN): number {
	const clamped = Math.min(Math.max(minutes, 0), windowMin);
	return Math.sqrt(clamped / windowMin);
}

export const TICKS: { at: number; label: string }[] = [
	{ at: 0, label: '0' },
	{ at: 5, label: '5 min' },
	{ at: 60, label: '1 h' },
	{ at: 240, label: '4 h' },
	{ at: 720, label: '12 h' },
	{ at: 1440, label: '24 h' },
	{ at: 2880, label: '48 h' },
	{ at: 4320, label: '72 h' }
];

export interface ChatTally {
	answers: number;
	contradicted: number;
}

export function lanesFrom(
	runs: DoorRun[],
	messages: Message[],
	doorHref?: (door: Door) => string,
	chat?: ChatTally | null
): TimelineLane[] {
	const byDoor = new Map<Door, DoorRun>();
	for (const r of runs) if (!byDoor.has(r.door)) byDoor.set(r.door, r);
	const ordered = DOOR_ORDER.flatMap((d) => (byDoor.has(d) ? [byDoor.get(d)!] : []));
	return ordered.map((run) => {
		const knock = run.knocked_at_sim ? Date.parse(run.knocked_at_sim) : null;
		const marks: TimelineMark[] =
			knock === null
				? []
				: messages
						.filter((m) => m.direction === 'in' && m.door === run.door)
						.map((m) => ({
							at: (Date.parse(m.received_at_sim) - knock) / 60000,
							kind: (m.kind === 'buyer' ? 'unknown' : m.kind) as ReplyKind,
							label: m.subject || '(no subject)'
						}))
						.filter((m) => m.at >= 0)
						.sort((a, b) => a.at - b.at);
		let note: string | null = null;
		if (run.state === 'blocked') note = `Blocked, not tested${run.blocked_reason ? `: ${run.blocked_reason}` : ''}`;
		else if (run.state === 'failed') note = run.error ?? 'Could not be tested';
		else if (run.state === 'not_found') note = 'Door not found on the site';
		let summary: string | null = null;
		let contradicted = false;
		if (run.door === 'chat_widget' && chat && chat.answers > 0) {
			contradicted = chat.contradicted > 0;
			summary = contradicted
				? `${chat.contradicted} of ${chat.answers} answers contradict the site`
				: `${chat.answers} answers, none contradict the site`;
		} else if (run.door === 'chat_widget' && run.facts['online'] === false) {
			summary = 'widget offline';
		}
		return {
			door: run.door,
			state: run.state,
			knocked: knock !== null,
			marks,
			note,
			summary,
			contradicted,
			href: doorHref?.(run.door)
		};
	});
}

import { describe, expect, it } from 'vitest';
import type { DoorRun, Message } from '../api/types';
import { minutes, money } from '../format';
import { WINDOW_MIN, lanesFrom, scale } from '../timeline';

const run = (door: DoorRun['door'], state: DoorRun['state'], knocked = '2026-12-14T08:00:00Z'): DoorRun => ({
	id: door,
	door,
	window: 'weekday_morning',
	state,
	steps: [],
	blocked_reason: state === 'blocked' ? 'CAPTCHA on the form' : null,
	error: null,
	knocked_at_sim: state === 'blocked' ? null : knocked,
	first_reply_at_sim: null,
	first_reply_kind: null,
	first_human_reply_at_sim: null,
	facts: {},
	has_screenshot: false
});

const reply = (door: Message['door'], at: string, kind: Message['kind']): Message => ({
	id: `${door}-${at}`,
	door,
	direction: 'in',
	transport: 'lab',
	from_addr: 'a@northwind-signals.example',
	from_name: null,
	to_addr: 'buyer+x@fernhollow.example',
	subject: 's',
	body_text: '',
	kind,
	classification: {},
	placement: 'inbox',
	auth: {},
	links: {},
	received_at_sim: at
});

describe('scale', () => {
	it('maps the watch window to 0..1 on a square-root curve', () => {
		expect(scale(0)).toBe(0);
		expect(scale(WINDOW_MIN)).toBe(1);
		expect(scale(WINDOW_MIN * 2)).toBe(1);
		expect(scale(-5)).toBe(0);
		expect(scale(WINDOW_MIN / 4)).toBeCloseTo(0.5);
	});
});

describe('lanesFrom', () => {
	it('orders doors, times replies from each knock and ignores outbound mail', () => {
		const lanes = lanesFrom(
			[run('support_inbox', 'answered'), run('demo_form', 'answered'), run('sales_inbox', 'ghosted')],
			[
				reply('demo_form', '2026-12-15T10:00:00Z', 'human'),
				reply('demo_form', '2026-12-14T08:02:00Z', 'auto_reply'),
				{ ...reply('sales_inbox', '2026-12-14T08:01:00Z', 'buyer'), direction: 'out' }
			]
		);
		expect(lanes.map((l) => l.door)).toEqual(['demo_form', 'sales_inbox', 'support_inbox']);
		expect(lanes[0].marks.map((m) => [m.kind, m.at])).toEqual([
			['auto_reply', 2],
			['human', 26 * 60]
		]);
		expect(lanes[1].marks).toEqual([]);
	});

	it('notes blocked doors and summarises the chat widget', () => {
		const lanes = lanesFrom([run('demo_form', 'blocked'), run('chat_widget', 'answered')], [], undefined, {
			answers: 10,
			contradicted: 2
		});
		expect(lanes[0].note).toBe('Blocked, not tested: CAPTCHA on the form');
		expect(lanes[0].knocked).toBe(false);
		expect(lanes[1].summary).toBe('2 of 10 answers contradict the site');
		expect(lanes[1].contradicted).toBe(true);
	});
});

describe('format', () => {
	it('formats durations and money for people', () => {
		expect(minutes(null)).toBe('—');
		expect(minutes(0.5)).toBe('30 s');
		expect(minutes(1.7)).toBe('1.7 min');
		expect(minutes(26 * 60)).toBe('26 h');
		expect(minutes(4320)).toBe('3.0 d');
		expect(money(97901)).toBe('€97,901');
	});
});

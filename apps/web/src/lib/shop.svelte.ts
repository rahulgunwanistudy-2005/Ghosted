import { getContext, setContext } from 'svelte';
import { ApiError, api } from './api/client.ts';
import type { Message, Shop, ShopEvent } from './api/types.ts';

const KEY = Symbol('shop');
const LIVE = new Set(['approved', 'knocking', 'watching', 'adjudicating']);

/** One shop, kept current from the server's event stream. */
export class ShopStore {
	shop = $state<Shop | null>(null);
	events = $state<ShopEvent[]>([]);
	messages = $state<Message[]>([]);
	error = $state<ApiError | null>(null);
	connection = $state<'connecting' | 'live' | 'offline' | 'idle'>('idle');
	/** Wall-clock ms when `shop` was fetched; the simulated clock runs on from there. */
	fetchedAt = $state(0);
	tick = $state(Date.now());

	#source: EventSource | null = null;
	#timer: ReturnType<typeof setInterval> | null = null;
	#pending: ReturnType<typeof setTimeout> | null = null;

	constructor(readonly id: string) {}

	get live(): boolean {
		return this.shop !== null && LIVE.has(this.shop.state);
	}

	get preparing(): boolean {
		const stage = this.shop?.prepare_status.stage;
		return this.shop?.state === 'draft' && stage !== 'ready' && stage !== 'failed';
	}

	/** Simulated "now" in ms, advancing locally between fetches. */
	get simNow(): number | null {
		if (!this.shop) return null;
		const base = Date.parse(this.shop.sim_now);
		const factor = this.shop.clock_mode === 'compressed' ? this.shop.compression : 1;
		return base + (this.tick - this.fetchedAt) * factor;
	}

	async load(): Promise<void> {
		try {
			const [shop, messages] = await Promise.all([api.shop(this.id), api.messages(this.id)]);
			this.shop = shop;
			this.messages = messages;
			this.fetchedAt = Date.now();
			this.tick = this.fetchedAt;
			this.error = null;
		} catch (e) {
			this.error = e instanceof ApiError ? e : new ApiError(0, String(e));
		}
	}

	start(): () => void {
		void this.load();
		this.#connect();
		this.#timer = setInterval(() => {
			this.tick = Date.now();
			// Preparation emits few events; poll it so the truth sheet appears promptly.
			if (this.preparing) this.#refreshSoon();
		}, 1000);
		return () => this.stop();
	}

	stop(): void {
		this.#source?.close();
		this.#source = null;
		if (this.#timer) clearInterval(this.#timer);
		if (this.#pending) clearTimeout(this.#pending);
	}

	#connect(): void {
		this.connection = 'connecting';
		const after = this.events.at(-1)?.id ?? 0;
		const src = new EventSource(`/api/shops/${this.id}/events?after=${after}`);
		this.#source = src;
		src.addEventListener('open', () => (this.connection = 'live'));
		src.addEventListener('shop', (msg) => {
			const e = JSON.parse((msg as MessageEvent<string>).data) as ShopEvent;
			if (this.events.some((x) => x.id === e.id)) return;
			this.events = [...this.events, e];
			this.#refreshSoon();
		});
		src.addEventListener('error', () => {
			this.connection = navigator.onLine ? 'connecting' : 'offline';
		});
	}

	#refreshSoon(): void {
		if (this.#pending) return;
		this.#pending = setTimeout(async () => {
			this.#pending = null;
			await this.load();
		}, 600);
	}
}

export function provideShop(store: ShopStore): void {
	setContext(KEY, store);
}

export function useShop(): ShopStore {
	return getContext<ShopStore>(KEY);
}

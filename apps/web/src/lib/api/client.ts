import type {
	ChatTurn,
	Claim,
	DomainRecord,
	Door,
	Fix,
	FunnelFacts,
	Me,
	Message,
	Prediction,
	PublicCheck,
	Report,
	Scenario,
	Shop,
	ShopEvent,
	ShopSummary,
	Trust,
	Verdict
} from './types';

export class ApiError extends Error {
	constructor(
		readonly status: number,
		message: string
	) {
		super(message);
	}
	get offline(): boolean {
		return this.status === 0;
	}
}

function detailOf(body: unknown, fallback: string): string {
	if (body && typeof body === 'object' && 'detail' in body) {
		const d = (body as { detail: unknown }).detail;
		if (typeof d === 'string') return d;
		if (Array.isArray(d) && d[0] && typeof d[0] === 'object' && 'msg' in d[0]) {
			return String((d[0] as { msg: unknown }).msg);
		}
	}
	return fallback;
}

async function request<T>(
	method: string,
	path: string,
	body?: unknown,
	fetcher: typeof fetch = fetch
): Promise<T> {
	let res: Response;
	try {
		res = await fetcher(path, {
			method,
			credentials: 'same-origin',
			headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
			body: body === undefined ? undefined : JSON.stringify(body)
		});
	} catch {
		throw new ApiError(0, 'Ghosted cannot be reached. Check your connection and try again.');
	}
	const text = await res.text();
	let parsed: unknown;
	try {
		parsed = text ? JSON.parse(text) : null;
	} catch {
		parsed = null;
	}
	if (!res.ok) {
		const fallback =
			res.status >= 500
				? 'The server hit an error. Try again in a minute.'
				: `Request failed (${res.status}).`;
		throw new ApiError(res.status, detailOf(parsed, fallback));
	}
	return parsed as T;
}

const get = <T>(p: string, f?: typeof fetch) => request<T>('GET', p, undefined, f);

export const api = {
	me: (f?: typeof fetch) => get<Me>('/api/auth/me', f),
	magicLink: (email: string) =>
		request<{ sent: boolean; dev_link: string | null }>('POST', '/api/auth/magic', { email }),
	logout: () => request<unknown>('POST', '/api/auth/logout'),

	publicCheck: (domain: string) => request<PublicCheck>('POST', '/api/public-check', { domain }),
	trust: (f?: typeof fetch) => get<Trust>('/api/trust', f),

	createLabShop: (scenario: Scenario) =>
		request<{ id: string }>('POST', '/api/lab/shops', { scenario }),
	shops: (f?: typeof fetch) => get<ShopSummary[]>('/api/shops', f),
	shop: (id: string, f?: typeof fetch) => get<Shop>(`/api/shops/${id}`, f),
	events: (id: string, after = 0) => get<ShopEvent[]>(`/api/shops/${id}/events.json?after=${after}`),
	claims: (id: string) => get<Claim[]>(`/api/shops/${id}/claims`),
	addClaim: (id: string, text: string, topic: string) =>
		request<Claim>('POST', `/api/shops/${id}/claims`, { text, topic }),
	decideClaim: (id: string, claimId: string, change: { status?: Claim['status']; text?: string }) =>
		request<Claim>('PATCH', `/api/shops/${id}/claims/${claimId}`, change),
	bulkClaims: (id: string, ids: string[], status: 'confirmed' | 'rejected') =>
		request<unknown>('POST', `/api/shops/${id}/claims/bulk`, { ids, status }),
	setPredictions: (id: string, predictions: Prediction[]) =>
		request<unknown>('PUT', `/api/shops/${id}/predictions`, { predictions }),
	setFunnel: (id: string, facts: FunnelFacts) =>
		request<unknown>('PUT', `/api/shops/${id}/funnel`, { facts }),
	approve: (id: string, doors: Door[]) =>
		request<unknown>('POST', `/api/shops/${id}/approve`, { doors, understood: true }),
	cancel: (id: string) => request<unknown>('POST', `/api/shops/${id}/cancel`),
	messages: (id: string) => get<Message[]>(`/api/shops/${id}/messages`),
	setReplyKind: (id: string, messageId: string, kind: string, reason: string) =>
		request<unknown>('POST', `/api/shops/${id}/messages/${messageId}/kind`, { kind, reason }),
	chat: (id: string) => get<ChatTurn[]>(`/api/shops/${id}/chat`),
	verdicts: (id: string) => get<Verdict[]>(`/api/shops/${id}/verdicts`),
	challenge: (
		id: string,
		verdictId: string,
		body: { reason: string; decision: 'override' | 'upheld'; override_verdict?: string | null }
	) => request<unknown>('POST', `/api/shops/${id}/verdicts/${verdictId}/challenge`, body),
	fixes: (id: string) => get<Fix[]>(`/api/shops/${id}/fixes`),
	decideFix: (
		id: string,
		fixId: string,
		body: { status: Fix['status']; body?: string; note?: string }
	) => request<Fix>('POST', `/api/shops/${id}/fixes/${fixId}`, body),
	report: (id: string) => get<Report>(`/api/shops/${id}/report`),
	screenshotUrl: (id: string, runId: string) => `/api/shops/${id}/doors/${runId}/screenshot`,

	domains: (f?: typeof fetch) => get<DomainRecord[]>('/api/domains', f),
	addDomain: (domain: string) => request<DomainRecord>('POST', '/api/domains', { domain }),
	verifyDomain: (id: string) => request<DomainRecord>('POST', `/api/domains/${id}/verify`),
	teamNotice: (id: string, version: string) =>
		request<DomainRecord>('POST', `/api/domains/${id}/team-notice`, { version, confirmed: true }),
	cohortConsent: (id: string, consent: boolean) =>
		request<DomainRecord>(
			'POST',
			`/api/domains/${id}/cohort-consent${consent ? '' : '?revoke=true'}`
		),
	startRealShop: (domainId: string) =>
		request<{ id: string }>('POST', '/api/real/shops', { domain_id: domainId })
};

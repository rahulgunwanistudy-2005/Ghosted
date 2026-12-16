export function minutes(m: number | null | undefined): string {
	if (m === null || m === undefined || Number.isNaN(m)) return '—';
	if (m < 1) return `${Math.max(1, Math.round(m * 60))} s`;
	if (m < 60) return `${m < 10 ? m.toFixed(1) : Math.round(m)} min`;
	const h = m / 60;
	if (h < 48) return `${h < 10 ? h.toFixed(1) : Math.round(h)} h`;
	return `${(h / 24).toFixed(1)} d`;
}

const EUR = new Intl.NumberFormat('en-IE', {
	style: 'currency',
	currency: 'EUR',
	maximumFractionDigits: 0
});

export function money(n: number | null | undefined): string {
	if (n === null || n === undefined) return '—';
	return EUR.format(Math.round(n));
}

export function pct(n: number): string {
	return `${Math.round(n * 1000) / 10}%`;
}

export function minutesBetween(a: string | null, b: string | null): number | null {
	if (!a || !b) return null;
	return (Date.parse(b) - Date.parse(a)) / 60000;
}

const DT = new Intl.DateTimeFormat('en-GB', {
	weekday: 'short',
	hour: '2-digit',
	minute: '2-digit',
	timeZone: 'Europe/Paris'
});

export function simTime(iso: string | null | undefined): string {
	return iso ? DT.format(new Date(iso)) : '—';
}

const DATE = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

export function date(iso: string | null | undefined): string {
	return iso ? DATE.format(new Date(iso)) : '—';
}

export function host(url: string | null | undefined): string {
	if (!url) return '';
	if (url.startsWith('mailto:')) return url.slice(7);
	try {
		const u = new URL(url);
		return u.host + (u.pathname === '/' ? '' : u.pathname);
	} catch {
		return url;
	}
}

export function plural(n: number, one: string, many = `${one}s`): string {
	return `${n} ${n === 1 ? one : many}`;
}

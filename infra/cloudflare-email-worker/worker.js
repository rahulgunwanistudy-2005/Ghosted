// Cloudflare Email Worker: forwards each message routed to the persona domain to Ghosted.
// Bindings (wrangler secrets): GHOSTED_INBOUND_URL, GHOSTED_INBOUND_HMAC_SECRET.
// The signature matches ghosted_engine.inbox.signing: HMAC-SHA256 over "{timestamp}.{body}".

async function sign(secret, ts, body) {
	const key = await crypto.subtle.importKey(
		'raw',
		new TextEncoder().encode(secret),
		{ name: 'HMAC', hash: 'SHA-256' },
		false,
		['sign']
	);
	const prefix = new TextEncoder().encode(`${ts}.`);
	const data = new Uint8Array(prefix.length + body.length);
	data.set(prefix, 0);
	data.set(body, prefix.length);
	const mac = await crypto.subtle.sign('HMAC', key, data);
	return 'sha256=' + [...new Uint8Array(mac)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

export default {
	async email(message, env) {
		const body = new Uint8Array(await new Response(message.raw).arrayBuffer());
		const ts = Math.floor(Date.now() / 1000).toString();
		const res = await fetch(env.GHOSTED_INBOUND_URL, {
			method: 'POST',
			headers: {
				'Content-Type': 'message/rfc822',
				'X-Ghosted-Timestamp': ts,
				'X-Ghosted-Signature': await sign(env.GHOSTED_INBOUND_HMAC_SECRET, ts, body)
			},
			body
		});
		if (!res.ok) {
			// A non-2xx makes Cloudflare report the failure; nothing is stored here.
			message.setReject(`Ghosted inbound returned ${res.status}`);
		}
	}
};

// Mnfz on Cloudflare Containers.
//
// One container (the repo's Dockerfile: FastAPI on port 8001) runs behind this Worker.
// The container's disk is wiped whenever it sleeps, so the waitlist is kept in D1 and
// served here; everything else is forwarded to the container unchanged.
import { DurableObject } from "cloudflare:workers";

interface Env {
	MNFZ: DurableObjectNamespace<Mnfz>;
	DB: D1Database;
	GOOGLE_CLIENT_ID?: string;
	JWT_SECRET?: string;
	ADMIN_KEY?: string;
	AZURE_TTS_ENABLED?: string;
	AZURE_SPEECH_KEY?: string;
	AZURE_SPEECH_REGION?: string;
}

const PORT = 8001;
const INSTANCE = "standard-2"; // 1 vCPU, 6 GiB: Piper, tiny-voca and PDF rendering at once
const INACTIVITY_TIMEOUT_MS = 15 * 60 * 1000;
const READY_TIMEOUT_MS = 120 * 1000;
// Settings the Python app reads from its environment, passed through when set.
const APP_ENV = [
	"GOOGLE_CLIENT_ID",
	"JWT_SECRET",
	"ADMIN_KEY",
	"AZURE_TTS_ENABLED",
	"AZURE_SPEECH_KEY",
	"AZURE_SPEECH_REGION",
] as const;

export class Mnfz extends DurableObject<Env> {
	private starting: Promise<void> | undefined;

	constructor(ctx: DurableObjectState, env: Env) {
		super(ctx, env);
		const container = ctx.container!;
		if (container.running) {
			void ctx.blockConcurrencyWhile(() => container.setInactivityTimeout(INACTIVITY_TIMEOUT_MS));
		}
	}

	async fetch(request: Request): Promise<Response> {
		// Concurrent requests share one startup and readiness check.
		this.starting ??= this.startAndWait().finally(() => {
			this.starting = undefined;
		});
		await this.starting;

		const url = new URL(request.url);
		url.protocol = "http:";
		url.host = "container";
		const forwarded = new Request(url, request);
		forwarded.headers.delete("host");
		return this.ctx.container!.getTcpPort(PORT).fetch(forwarded);
	}

	private async startAndWait(): Promise<void> {
		const container = this.ctx.container!;
		if (!container.running) {
			const env: Record<string, string> = {};
			for (const name of APP_ENV) {
				const value = this.env[name];
				if (value) env[name] = value;
			}
			// Internet access: Google sign-in verification and (if enabled) Azure Speech.
			container.start({ image: container.images.base, instance: INSTANCE, enableInternet: true, env });
		}
		await container.setInactivityTimeout(INACTIVITY_TIMEOUT_MS);

		const port = container.getTcpPort(PORT);
		const deadline = Date.now() + READY_TIMEOUT_MS;
		let lastError: unknown;
		while (Date.now() < deadline) {
			try {
				const response = await port.fetch("http://container/voices", { signal: AbortSignal.timeout(2000) });
				await response.body?.cancel();
				if (response.ok) return;
				lastError = new Error(`Readiness check returned ${response.status}`);
			} catch (error) {
				lastError = error;
			}
			await scheduler.wait(300);
		}
		throw new Error(`Mnfz container did not become ready on port ${PORT}`, { cause: lastError });
	}
}

// ── Waitlist (same rules and messages as join_waitlist / admin_waitlist in app.py) ──

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

const json = (body: unknown, status = 200) =>
	new Response(JSON.stringify(body), {
		status,
		headers: { "content-type": "application/json; charset=utf-8" },
	});

async function joinWaitlist(request: Request, env: Env): Promise<Response> {
	let body: { name?: unknown; email?: unknown };
	try {
		body = await request.json();
	} catch {
		body = {};
	}
	const name = String(body.name ?? "").trim();
	const email = String(body.email ?? "").trim().toLowerCase();
	if (name.length < 2) return json({ error: "الرجاء إدخال اسمك." }, 400);
	if (!EMAIL_RE.test(email)) return json({ error: "الرجاء إدخال بريد إلكتروني صحيح." }, 400);
	const result = await env.DB.prepare(
		"INSERT OR IGNORE INTO waitlist (email, name, product, created_at) VALUES (?, ?, 'mnfz-desktop', ?)",
	)
		.bind(email, name, Date.now() / 1000)
		.run();
	return json({ ok: true, status: result.meta.changes > 0 ? "added" : "exists" });
}

function sameSecret(given: string, expected: string): boolean {
	const a = new TextEncoder().encode(given);
	const b = new TextEncoder().encode(expected);
	return a.byteLength === b.byteLength && crypto.subtle.timingSafeEqual(a, b);
}

const escapeHtml = (value: unknown) =>
	String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#x27;" })[c]!);

async function adminWaitlist(url: URL, env: Env): Promise<Response> {
	const key = url.searchParams.get("key") ?? "";
	if (!env.ADMIN_KEY || !sameSecret(key, env.ADMIN_KEY)) return json({ detail: "Forbidden" }, 403);

	const { results } = await env.DB.prepare(
		"SELECT name, email, product, created_at FROM waitlist ORDER BY created_at DESC",
	).all<{ name: string; email: string; product: string; created_at: number }>();
	const rows = results
		.map((e, i) => {
			const when = new Date(e.created_at * 1000).toISOString().slice(0, 16).replace("T", " ") + " UTC";
			return `<tr><td>${i + 1}</td><td>${escapeHtml(e.name)}</td><td>${escapeHtml(e.email)}</td><td>${escapeHtml(e.product)}</td><td>${escapeHtml(when)}</td></tr>`;
		})
		.join("");
	const body =
		rows || '<tr><td colspan="5" style="text-align:center;color:#888;padding:24px">لا توجد تسجيلات بعد.</td></tr>';
	const page = `<!doctype html><html lang="ar" dir="rtl"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>قائمة انتظار منفذ لسطح المكتب</title>
<style>
  body{font-family:system-ui,-apple-system,'Segoe UI',Tahoma,sans-serif;background:#0f1722;color:#e8eef4;margin:0;padding:32px}
  h1{font-size:1.4rem;margin:0 0 4px}
  .sub{color:#9fb0c0;font-size:.9rem;margin-bottom:24px}
  table{width:100%;border-collapse:collapse;background:#16212e;border-radius:12px;overflow:hidden}
  th,td{padding:11px 14px;text-align:right;border-bottom:1px solid #233140;font-size:.9rem}
  th{background:#1d2a39;color:#c9a227;font-weight:700}
  tr:last-child td{border-bottom:none}
  td{color:#dce6ef}
  .count{display:inline-block;background:#c9a227;color:#0f1722;font-weight:800;border-radius:999px;padding:2px 12px;font-size:.85rem}
</style></head><body>
<h1>قائمة انتظار — منفذ لسطح المكتب</h1>
<div class="sub">إجمالي التسجيلات: <span class="count">${results.length}</span></div>
<table><thead><tr><th>#</th><th>الاسم</th><th>البريد الإلكتروني</th><th>المنتج</th><th>تاريخ التسجيل</th></tr></thead>
<tbody>${body}</tbody></table>
</body></html>`;
	return new Response(page, {
		headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store, max-age=0" },
	});
}

export default {
	async fetch(request: Request, env: Env): Promise<Response> {
		const url = new URL(request.url);
		if (url.pathname === "/waitlist" && request.method === "POST") return joinWaitlist(request, env);
		if (url.pathname === "/admin/waitlist" && request.method === "GET") return adminWaitlist(url, env);

		// The app rate-limits by the last X-Forwarded-For entry and marks cookies Secure
		// from X-Forwarded-Proto (uvicorn --proxy-headers), so set both from what Cloudflare saw.
		const headers = new Headers(request.headers);
		const ip = request.headers.get("cf-connecting-ip");
		if (ip) headers.set("x-forwarded-for", ip);
		else headers.delete("x-forwarded-for");
		headers.set("x-forwarded-proto", url.protocol.replace(":", ""));
		return env.MNFZ.getByName("main").fetch(new Request(request, { headers }));
	},
} satisfies ExportedHandler<Env>;

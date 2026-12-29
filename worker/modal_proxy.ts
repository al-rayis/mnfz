import { arrivingPage, leavingPage } from "./move_page.ts";

const MODAL_ORIGIN = "https://al-rayis--mnfz.us-east.modal.run";
const HOME = "https://mnfz.app";
const FORMER = "https://mnfz.tech"; // the reader's address until December 2026

interface Env {
  /** "moved" once mnfz.tech stops showing the reader. Anything else keeps the reader there. */
  MNFZ_TECH?: string;
  /** The Worker holding the mnfz.tech site. */
  TECH_SITE?: { fetch(request: Request): Promise<Response> };
  /** Where the reader itself runs. Only set outside Modal, see deploy/. */
  READER_ORIGIN?: string;
}

// Programs keep calling the address they were set up with, and many do not follow a redirect on
// a POST: connected assistants, the browser extension and the WhatsApp webhook. The second line is
// for reader tabs still open from before the move: a 404 there would drop edits waiting to be saved.
const PROGRAMS = new RegExp("^/(" + [
  "mcp|connect|voices|synthesize|oauth/(token|register)|\\.well-known/(oauth-protected-resource(/mcp)?|oauth-authorization-server|openid-configuration)|api/.*|audio/.*",
  "user/.*|auth/.*|extract|synthesize/chunks|page-image/.*|voice-clone/.*|study-buddy/.*|ui/.*|assets/.*|samples/.*",
].join("|") + ")$");

// Pages of the reader itself. "/" counts only when it carries a reader link such as /?doc=…&page=3.
const READER_PAGES = /^\/(mnjm|voice-studio|move)$/;
const READER_LINK = ["doc", "page", "note", "space", "return"];

// Everything else the reader answered by name.
const READER_OTHER = /^\/(oauth\/authorize|approve|pair(\/.*)?|desktop(\/.*)?|install\.sh|chrome-extension\.zip|admin\/waitlist)$/;

export default {
  async fetch(request: Request, env: Env = {}): Promise<Response> {
    const incoming = new URL(request.url);

    // Canonicalise www → apex so Google OAuth (registered for the apex origin)
    // and localStorage-backed state work no matter how the user typed the URL.
    if (incoming.hostname.startsWith("www.")) {
      incoming.hostname = incoming.hostname.slice(4);
      return Response.redirect(incoming.toString(), 301);
    }

    // Secret-bearing connection links are retired. Refuse them here so the path never
    // reaches the origin or its logs, and never echo it.
    if (/^\/mcp\/./.test(incoming.pathname)) {
      return new Response(JSON.stringify({ error: "This address is retired. Connect the assistant again." }), {
        status: 410,
        headers: { "Content-Type": "application/json", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer" },
      });
    }

    const { pathname, search, searchParams } = incoming;
    if (incoming.origin === HOME && pathname === "/move") return arrivingPage(FORMER);
    if (incoming.origin === FORMER && env.MNFZ_TECH === "moved" && !PROGRAMS.test(pathname)) {
      const link = pathname === "/" && READER_LINK.some((name) => searchParams.has(name));
      if (link || READER_PAGES.test(pathname)) return leavingPage(HOME, pathname === "/move" ? "/" : pathname + search);
      if (READER_OTHER.test(pathname)) return Response.redirect(HOME + pathname + search, 302);
      return env.TECH_SITE ? env.TECH_SITE.fetch(request) : leavingPage(HOME, "/");
    }

    return toReader(request, incoming, env.READER_ORIGIN || MODAL_ORIGIN);
  },
};

async function toReader(request: Request, incoming: URL, origin: string): Promise<Response> {
  const target = new URL(incoming.pathname + incoming.search, origin);

  const headers = new Headers(request.headers);
  headers.set("Host", new URL(origin).host);
  headers.set("X-Forwarded-Host", incoming.host);
  headers.set("X-Mnfz-Host", incoming.host); // Modal replaces X-Forwarded-Host with its own
  headers.set("X-Forwarded-Proto", "https");

  const init: RequestInit = {
    method: request.method,
    headers,
    redirect: "manual",
  };

  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = request.body;
  }

  const upstream = await fetch(target.toString(), init);
  const respHeaders = new Headers(upstream.headers);

  const loc = respHeaders.get("location");
  if (loc && loc.startsWith(origin)) {
    respHeaders.set("location", loc.replace(origin, incoming.origin));
  }

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: respHeaders,
  });
}

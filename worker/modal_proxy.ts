const MODAL_ORIGIN = "https://al-rayis--mnfz.us-east.modal.run";

export default {
  async fetch(request: Request): Promise<Response> {
    const incoming = new URL(request.url);
    const target = new URL(incoming.pathname + incoming.search, MODAL_ORIGIN);

    const headers = new Headers(request.headers);
    headers.set("Host", new URL(MODAL_ORIGIN).host);
    headers.set("X-Forwarded-Host", incoming.host);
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
    if (loc && loc.startsWith(MODAL_ORIGIN)) {
      respHeaders.set("location", loc.replace(MODAL_ORIGIN, incoming.origin));
    }

    return new Response(upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: respHeaders,
    });
  },
};

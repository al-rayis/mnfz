# mnfz.tech and mnfz.org

Static pages in English and Arabic. The only server code is `contact.mjs`, the contact form. No paid services.

The contact form emails through Cloudflare Email Sending, from contact-form@mnfz.tech. It needs, once: `npx wrangler email sending enable mnfz.tech`, and your inbox confirmed as a destination address (`npx wrangler email routing addresses create <address>`, then the link in the email).

- `build.mjs` holds all the text and pictures, `site.css` the look. `node build.mjs` writes `tech/public` and `org/public`.
- `CUTOVER=1 node build.mjs` points the reader links at https://mnfz.tech/move and https://mnfz.app/desktop. Deploy both sites from that build when the reader moves; before then use plain `node build.mjs`.
- The contact address in `tech/wrangler.jsonc` and `org/wrangler.jsonc` is a placeholder, because this repository is public. Deploy to Cloudflare from `tech/` or `org/` with your own address in an ignored copy:
  `sed 's/you@example.com/YOUR ADDRESS/g' wrangler.jsonc > wrangler.local.jsonc && npx wrangler deploy -c wrangler.local.jsonc`. `org-www/` only redirects www.mnfz.org.
- `node shot.mjs` checks every page at four widths for overflow, broken links and script errors.
- Fonts: Google Sans and IBM Plex Sans Arabic, both under the SIL Open Font License.

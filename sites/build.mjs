// Builds the static pages for mnfz.tech and mnfz.org, in English and Arabic.
//   node build.mjs            reader links go to mnfz.tech, where the reader is today
//   CUTOVER=1 node build.mjs  for the day the reader moves to mnfz.app
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';

// /move sends people on to mnfz.app, first offering to bring books kept in this browser.
const CUTOVER = process.env.CUTOVER === '1';
const READER = CUTOVER ? 'https://mnfz.tech/move' : 'https://mnfz.tech';
const DESKTOP = CUTOVER ? 'https://mnfz.app/desktop' : 'https://mnfz.tech/desktop';
const REPO = 'https://github.com/al-rayis/mnfz';
const here = import.meta.dirname;
const css = fs.readFileSync(path.join(here, 'site.css'), 'utf8');
// Browsers keep /site files for a day, so a changed file needs a new address.
const v = (...files) => createHash('sha256').update(Buffer.concat(files.map(f => fs.readFileSync(path.join(here, f))))).digest('hex').slice(0, 8);

const bot = `<symbol id="bot" viewBox="4 0 46 50"><g transform="translate(12 1.2) rotate(45 24 14)" fill="none" stroke="var(--wave)" stroke-linecap="round"><path d="M11.5 6.8Q24 1.5 36.5 6.8" stroke-width="2.3" opacity=".45"/><path d="M14.5 11.2Q24 6.8 33.5 11.2" stroke-width="2.4" opacity=".7"/><path d="M17.5 15.6Q24 12.2 30.5 15.6" stroke-width="2.5"/></g><g stroke="#192038" stroke-width="2.4" stroke-linecap="round"><path d="M19.5 26l-5-6M28.5 26l5-7.8"/><rect x="8.5" y="25.5" width="31" height="22.5" rx="6.5" fill="#EAF1FF"/><path d="M16.4 39.2Q24 45.2 31.6 39.2" fill="none"/></g><rect x="11.5" y="28" width="25" height="4.2" rx="2.1" fill="#fff" opacity=".6"/><circle cx="14.2" cy="19.4" r="2.3" fill="var(--wave)"/><circle cx="33.8" cy="17.6" r="2.4" fill="var(--wave)"/><g fill="#192038"><circle cx="18.2" cy="34.2" r="2.1"/><circle cx="29.8" cy="34.2" r="2.1"/></g></symbol>`;

// The word منفذ means an opening, so both sites open on a doorway.
const arcs = (x, y, rs, stroke, w) => rs.map(([r, o]) => `<path d="M${x} ${y - r}A${r} ${r} 0 0 1 ${x + r} ${y}" fill="none" stroke="${stroke}" stroke-width="${w}" stroke-linecap="round" opacity="${o}"/>`).join('');
const lines = (x, y, ws, gap, c) => ws.map((w, i) => `<rect x="${x}" y="${y + i * gap}" width="${w}" height="9" rx="4.5" fill="${c}"/>`).join('');

const techScene = `<svg class="bench" viewBox="0 0 1240 430" preserveAspectRatio="xMidYMax slice" aria-hidden="true"><defs>${bot}</defs>
<rect y="372" width="1240" height="58" fill="#0842A0"/>
${arcs(706, 150, [[250, .5], [330, .32], [410, .18]], '#6FA5F5', 30)}
<rect x="46" y="112" width="330" height="260" rx="18" fill="#0842A0"/><rect x="36" y="100" width="330" height="272" rx="18" fill="#FFFEFA"/><path d="M36 146v-28a18 18 0 0 1 18-18h294a18 18 0 0 1 18 18v28z" fill="#D3E3FD"/><g fill="#0B57D0"><circle cx="62" cy="123" r="6"/><circle cx="82" cy="123" r="6" opacity=".6"/><circle cx="102" cy="123" r="6" opacity=".3"/></g>
${lines(62, 172, [150], 0, '#192038')}${lines(62, 200, [210, 176], 22, '#D5DAE3')}<rect x="62" y="252" width="92" height="34" rx="17" fill="#0B57D0"/><rect x="62" y="306" width="84" height="48" rx="8" fill="#D3E3FD"/><rect x="158" y="306" width="84" height="48" rx="8" fill="#D3E3FD"/><rect x="254" y="306" width="84" height="48" rx="8" fill="#D3E3FD"/>
<rect x="436" y="64" width="230" height="308" rx="12" fill="#0842A0"/><rect x="426" y="54" width="230" height="318" rx="12" fill="#fff"/>${lines(450, 84, [110], 0, '#192038')}${lines(450, 114, [182, 168, 182], 22, '#D5DAE3')}<rect x="444" y="176" width="194" height="46" rx="8" fill="#D3E3FD"/>${lines(450, 183, [182, 108], 22, '#0B57D0')}${lines(450, 240, [176, 182, 140, 182, 120], 22, '#D5DAE3')}
<use href="#bot" x="600" y="196" width="178" height="194" style="--wave:#A9C8FF"/>
<path d="M812 96h176a22 22 0 0 1 22 22v48a22 22 0 0 1-22 22H850l-30 26v-26h-8a22 22 0 0 1-22-22v-48a22 22 0 0 1 22-22z" fill="#fff"/>${lines(816, 122, [160, 116], 26, '#0B57D0')}
<rect x="800" y="250" width="230" height="122" rx="22" fill="#192038"/><g fill="#6FA5F5">${[22, 46, 70, 38, 58, 84, 50, 30, 62, 40, 24].map((h, i) => `<rect x="${826 + i * 17}" y="${311 - h / 2}" width="9" height="${h}" rx="4.5"/>`).join('')}</g>
<rect x="1072" y="110" width="132" height="124" rx="24" fill="#D3E3FD"/><text x="1138" y="198" text-anchor="middle" font-family="var(--font)" font-weight="700" font-size="72" fill="#0B57D0">ع</text>
<rect x="1072" y="248" width="132" height="124" rx="24" fill="#FFFEFA"/><text x="1138" y="336" text-anchor="middle" font-family="var(--font)" font-weight="700" font-size="72" fill="#192038">A</text></svg>`;

const sheet = (x, y, s, r) => `<g transform="translate(${x} ${y}) rotate(${r}) scale(${s})"><path d="M4 8h120v26H4z" fill="#02081C" opacity=".5"/><path d="M22 -14L146 -6 118 26 -12 16z" fill="#FFFEFA"/><path d="M28 -6l98 6M22 2l66 4M16 10l84 6" stroke="#9FB6DD" stroke-width="4" stroke-linecap="round"/></g>`;
const orgArcs = arcs(560, 262, [[210, .6], [280, .36], [350, .2]], '#1F55B5', 30);
const orgScene = `<svg class="scene" direction="ltr" viewBox="0 0 720 640" aria-hidden="true">
<defs>${bot}<linearGradient id="g1" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#1650B8"/><stop offset=".62" stop-color="#6FA5F5"/><stop offset="1" stop-color="#FCE9C4"/></linearGradient><clipPath id="c2"><path d="M220 500V260a170 170 0 0 1 340 0v240z"/></clipPath></defs>
${orgArcs}
<path d="M220 500h340l130 140H90z" fill="#28539B"/>
<path d="M194 500V260a196 196 0 0 1 392 0v240z" fill="#12285A"/>
<g clip-path="url(#c2)"><rect x="220" y="80" width="340" height="430" fill="url(#g1)"/>
<circle cx="410" cy="352" r="58" fill="#FFF6DC"/>
<g fill="#fff"><circle cx="290" cy="196" r="4"/><circle cx="352" cy="146" r="5"/><circle cx="428" cy="178" r="4"/><circle cx="498" cy="226" r="5"/><circle cx="318" cy="258" r="3"/></g><path d="M290 196l62-50 76 32 70 48M290 196l28 62 110-80" fill="none" stroke="#fff" stroke-width="1.6" opacity=".6"/>
<path d="M200 410q80-62 170-22t210-30v160H200z" fill="#5D8FD8"/><path d="M200 446q110-56 200-14t180-24v110H200z" fill="#2B62B6"/>
<path d="M200 480q150-40 380-6v50H200z" fill="#15438F"/>
<path d="M398 512q-54-34-8-54t2-38" fill="none" stroke="#FCE9C4" stroke-width="12" stroke-linecap="round"/>
<path d="M220 510V260a170 170 0 0 1 26-90v340z" fill="#0A1A3E" opacity=".35"/></g>
${sheet(330, 520, .72, 0)}${sheet(394, 556, .95, 3)}${sheet(320, 600, 1.2, -3)}
<ellipse cx="172" cy="590" rx="78" ry="12" fill="#02081C" opacity=".5"/>
<use href="#bot" x="84" y="398" width="178" height="194" style="--wave:#6FA5F5"/></svg>`;

// The Foundation's opening picture: pages of research drifting in from both sides towards the doorway.
const leaf = (x, y, w, h, turn, body, fill = '#FFFEFA') => `<g transform="translate(${x} ${y}) rotate(${turn})"><rect x="${-w / 2 + 12}" y="${-h / 2 + 14}" width="${w}" height="${h}" rx="12" fill="#02081C" opacity=".45"/><rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="12" fill="${fill}"/>${body}</g>`;
const leaves = {
  letter: (c, dir) => `<text x="${dir === 'rtl' ? 78 : -78}" y="-52" text-anchor="${dir === 'rtl' ? 'end' : 'start'}" font-family="var(--font)" font-weight="700" font-size="84" fill="#0B57D0"${dir === 'rtl' ? ' direction="ltr"' : ''}>${c}</text>${[156, 132, 156, 144, 90].map((w, i) => `<rect x="${dir === 'rtl' ? 78 - w : -78}" y="${-14 + i * 28}" width="${w}" height="10" rx="5" fill="${i === 1 ? '#FFD66B' : '#CBD5E6'}"/>`).join('')}`,
  chart: `${lines(-92, -58, [110], 0, '#141B30')}${[[-84, 34], [-48, 58], [-12, 46], [24, 84], [60, 104]].map(([x, h], i) => `<rect x="${x}" y="${76 - h}" width="24" height="${h}" rx="5" fill="${i === 4 ? '#0B57D0' : '#A9C8FF'}"/>`).join('')}`,
  web: `<path d="M-62 34L-22-34 40-10 66-60M40-10L22 48" fill="none" stroke="#0A3E99" stroke-width="5" stroke-linecap="round"/>${[[-62, 34, 13], [-22, -34, 17], [66, -60, 12], [22, 48, 12]].map(([x, y, q]) => `<circle cx="${x}" cy="${y}" r="${q}" fill="#0B57D0"/>`).join('')}<circle cx="40" cy="-10" r="22" fill="#fff"/>`,
  note: `<path d="M-52-30H46M-52 2H34M-52 34q12-18 24 0t24 0 24 0" fill="none" stroke="#8A5E00" stroke-width="8" stroke-linecap="round"/>`,
};
const orgWide = `<svg class="stage" viewBox="0 0 1600 500" preserveAspectRatio="xMidYMax slice" aria-hidden="true"><defs><linearGradient id="night" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#071230"/><stop offset="1" stop-color="#1B4390"/></linearGradient><linearGradient id="floor" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#1B4390"/><stop offset="1" stop-color="#0A1A3E"/></linearGradient></defs>
<rect width="1600" height="440" fill="url(#night)"/><g fill="#fff">${[[430, 60, 3], [520, 190, 2], [380, 250, 3], [560, 20, 2], [1050, 40, 3], [1130, 170, 2], [1210, 90, 3], [1090, 270, 3], [1010, 120, 2]].map(([x, y, q]) => `<circle cx="${x}" cy="${y}" r="${q}" opacity="${.4 + q * .13}"/>`).join('')}</g>
<path d="M0 392q200-80 430-24t340 20h200q180-66 340-22t290-26v160H0z" fill="#12306E"/><path d="M0 420h1600v80H0z" fill="url(#floor)"/>
<g transform="translate(480 10) scale(.82)">${orgScene.replace(/^<svg[^>]*>|<\/svg>$/g, '').replace(orgArcs, '')}</g>
<g class="sides">${leaf(118, -330, 210, 270, -9, leaves.letter('A'))}${leaf(300, -128, 236, 188, 7, leaves.chart)}${leaf(104, 60, 196, 170, -13, leaves.web, '#CFE0FC')}${leaf(318, 176, 150, 132, 11, leaves.note, '#FFD66B')}
${leaf(1482, -330, 210, 270, 9, leaves.letter('ع', 'rtl'))}${leaf(1296, -120, 196, 170, -8, leaves.web, '#CFE0FC')}${leaf(1492, 62, 236, 188, 12, leaves.chart)}${leaf(1284, 186, 150, 132, -10, leaves.note, '#FFD66B')}</g>
${sheet(330, 462, .8, -8)}${sheet(130, 440, .7, 6)}${sheet(1240, 456, .8, 9)}${sheet(1440, 446, .7, -8)}</svg>`;

const areaArt = {
  access: `<svg viewBox="0 0 480 240" aria-hidden="true"><path d="M240 74q-70-40-170-22v150q100-18 170 22 70-40 170-22V52Q310 34 240 74z" fill="#06306F" opacity=".4" transform="translate(8 10)"/><path d="M240 74q-70-40-170-22v150q100-18 170 22z" fill="#fff"/><path d="M240 74q70-40 170-22v150q-100-18-170 22z" fill="#DCE8FF"/><text x="150" y="156" text-anchor="middle" font-family="var(--font)" font-weight="700" font-size="82" fill="#0B57D0">A</text><text x="326" y="148" text-anchor="middle" font-family="var(--font)" font-weight="700" font-size="82" fill="#141B30">ع</text><path d="M96 60a144 60 0 0 1 288 0" transform="translate(0 4)" fill="none" stroke="#FFD66B" stroke-width="13" stroke-linecap="round"/><rect x="78" y="50" width="34" height="58" rx="15" fill="#FFD66B"/><rect x="368" y="50" width="34" height="58" rx="15" fill="#FFD66B"/></svg>`,
  move: `<svg viewBox="0 0 480 240" aria-hidden="true"><rect x="58" y="86" width="126" height="150" rx="10" fill="#B98613" opacity=".5"/><rect x="46" y="74" width="126" height="160" rx="10" fill="#fff"/>${lines(64, 98, [60], 0, '#141B30')}${lines(64, 124, [90, 78, 90, 64], 24, '#CBD5E6')}<path d="M186 176q60 20 90-26t70-58" fill="none" stroke="#8A5E00" stroke-width="5" stroke-dasharray="3 15" stroke-linecap="round"/><path d="M330 92l116-66-40 118-30-30z" fill="#fff"/><path d="M376 114l70-88-50 105z" fill="#C9DAF8"/><path d="M376 114v44l18-26z" fill="#0B57D0"/><path d="M236 72l66-34-22 66-18-16z" fill="#0B57D0"/><path d="M262 88l40-50-28 60z" fill="#0A3E99"/></svg>`,
  find: `<svg viewBox="0 0 480 240" aria-hidden="true"><path d="M70 176l84-96 96 58 82-92 84 76M250 138l30 72" fill="none" stroke="#6FA5F5" stroke-width="5" stroke-linecap="round"/>${[[70, 176, 17, '#6FA5F5'], [154, 80, 22, '#fff'], [332, 46, 19, '#fff'], [416, 122, 23, '#6FA5F5'], [280, 210, 14, '#6FA5F5']].map(([x, y, q, c]) => `<circle cx="${x}" cy="${y}" r="${q}" fill="${c}"/>`).join('')}<circle cx="250" cy="138" r="52" fill="#FFD66B" opacity=".22"/><circle cx="250" cy="138" r="31" fill="#FFD66B"/></svg>`,
  safe: `<svg viewBox="0 0 480 240" aria-hidden="true"><path d="M250 20q56 34 116 34v70q0 78-116 114-116-36-116-114V54q60 0 116-34z" fill="#0A3E99" opacity=".35"/><path d="M240 8q56 34 116 34v70q0 78-116 114-116-36-116-114V42q60 0 116-34z" fill="#0B57D0"/><path d="M240 8q56 34 116 34v70q0 78-116 114z" fill="#0A49B3"/><g transform="translate(240 128)"><rect x="-54" y="-42" width="108" height="78" rx="24" fill="#141B30"/><rect x="-45" y="-33" width="90" height="60" rx="16" fill="#EAF1FF"/><circle cx="-20" cy="-8" r="7" fill="#141B30"/><circle cx="20" cy="-8" r="7" fill="#141B30"/><path d="M-18 8q18 13 36 0" fill="none" stroke="#141B30" stroke-width="6" stroke-linecap="round"/></g></svg>`,
};

// The reader at work: one English page, one Arabic page, the spoken words lit.
const readerScene = `<svg class="scene" direction="ltr" viewBox="0 0 640 470" aria-hidden="true">
<rect x="34" y="34" width="300" height="352" rx="14" fill="#06306F" opacity=".35"/><rect x="20" y="22" width="300" height="352" rx="14" fill="#FFFEFA"/>
<rect x="324" y="66" width="300" height="352" rx="14" fill="#06306F" opacity=".35"/><rect x="312" y="54" width="300" height="352" rx="14" fill="#FFFEFA"/>
<g font-family="var(--font)" fill="#192038"><text x="50" y="74" font-size="22" font-weight="700">The brass lantern</text>
<g font-size="17"><rect x="44" y="96" width="246" height="60" rx="8" fill="#D3E3FD"/><rect x="114" y="98" width="70" height="27" rx="6" fill="#0B57D0"/><text x="50" y="118">A brass</text><text x="149" y="118" text-anchor="middle" fill="#fff">lantern</text><text x="192" y="118">glowed on</text><text x="50" y="146">the oak table that night.</text></g></g>
${lines(50, 180, [232, 214, 236, 150], 26, '#DCE0E8')}${lines(50, 300, [236, 208], 26, '#DCE0E8')}
<g font-family="var(--font)" fill="#192038" direction="rtl"><text x="582" y="106" font-size="22" font-weight="700">الفانوس النحاسي</text><g font-size="17"><text x="582" y="150">أضاء فانوس نحاسي طاولة البلوط</text><text x="582" y="178">في تلك الليلة.</text></g></g>
${[[346, 212, 236], [366, 238, 216], [350, 264, 232], [430, 290, 152]].map(([x, y, w]) => `<rect x="${x}" y="${y}" width="${w}" height="9" rx="4.5" fill="#DCE0E8"/>`).join('')}
<rect x="120" y="356" width="400" height="84" rx="42" fill="#06306F" opacity=".35"/><rect x="120" y="346" width="400" height="84" rx="42" fill="#192038"/>
<circle cx="164" cy="388" r="27" fill="#fff"/><path d="M157 375v26l20-13z" fill="#0B57D0"/>
<g fill="#6FA5F5">${[14, 26, 40, 22, 34, 48, 30, 18, 38, 26].map((h, i) => `<rect x="${212 + i * 14}" y="${388 - h / 2}" width="7" height="${h}" rx="3.5"/>`).join('')}</g><g fill="#fff" opacity=".28">${[20, 34, 16, 28, 40, 22, 30, 14, 24].map((h, i) => `<rect x="${352 + i * 14}" y="${388 - h / 2}" width="7" height="${h}" rx="3.5"/>`).join('')}</g></svg>`;

// The opening picture of mnfz.tech: the app at sunrise, reading aloud. Word widths are measured in the site fonts at 26px.
const story = {
  en: { t: 'The brass lantern', w: 'A brass lantern glowed on the oak table that night. Mira turned the page and let the voice carry on.'.split(' '), m: [17.4, 63.1, 80.9, 86.7, 30, 38.7, 42.4, 58.9, 47, 65.3, 50.9, 78.3, 38.7, 59.5, 43.9, 29.1, 38.7, 62.2, 60.7, 36.1], n: 10 },
  ar: { t: 'الفانوس النحاسي', w: 'أضاء فانوس نحاسي طاولة البلوط في تلك الليلة. قلبت ميرا الصفحة وتركت الصوت يكمل القراءة.'.split(' '), m: [45.2, 66.5, 64.1, 56, 61, 18.9, 38.6, 56.1, 51.8, 33.3, 76.3, 59.2, 68.7, 50.2, 66.7], n: 8 },
};
const spoken = (l, x0, x1, y, lead) => {
  let x = 0, row = 0;
  return story[l].w.map((w, i) => {
    const m = story[l].m[i];
    if (x + m > x1 - x0) { x = 0; row++; }
    const left = l === 'ar' ? x1 - x - m : x0 + x, base = y + row * lead;
    x += m + 9;
    return `${i < story[l].n ? `<rect class="say-w${i === 2 ? ' rest' : ''}" style="animation-delay:${i * .5}s" x="${left - 5}" y="${base - 27}" width="${m + 10}" height="38" rx="8" fill="#FFD66B"/>` : ''}<text x="${left + m / 2}" y="${base}" text-anchor="middle" font-size="26"${l === 'ar' ? ' direction="rtl"' : ''}>${w}</text>`;
  }).join('');
};
const appScene = (l) => {
  const ar = l === 'ar', o = ar ? 'en' : 'ar', tx = ar ? 1018 : 506, an = ar ? 'direction="rtl"' : '';
  return `<svg class="stage" viewBox="0 -64 1440 704" preserveAspectRatio="xMidYMin slice" aria-hidden="true"><defs>${bot}
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#0B57D0"/><stop offset=".5" stop-color="#5E9BF3"/><stop offset=".85" stop-color="#FFE7B8"/></linearGradient><linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#0B57D0"/><stop offset="1" stop-color="#0B57D0" stop-opacity="0"/></linearGradient><linearGradient id="h1" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#8DB8F7"/><stop offset="1" stop-color="#5A93EA"/></linearGradient><linearGradient id="h2" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#3D7DE0"/><stop offset="1" stop-color="#1E5FCB"/></linearGradient><linearGradient id="h3" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#12439C"/><stop offset="1" stop-color="#0A1A3E"/></linearGradient></defs>
<rect y="-64" width="1440" height="704" fill="url(#sky)"/>
<g fill="none" stroke="#fff" stroke-width="26"><circle cx="720" cy="400" r="430" opacity=".2"/><circle cx="720" cy="400" r="530" opacity=".13"/><circle cx="720" cy="400" r="630" opacity=".08"/></g>
<rect y="-64" width="1440" height="150" fill="url(#fade)"/><circle cx="1120" cy="318" r="74" fill="#FFF3D0"/>
<path d="M0 400q150-90 320-30t330-20 380 20 410-40v310H0z" fill="url(#h1)"/><path d="M0 480q200-110 420-30t420-10 600-20v220H0z" fill="url(#h2)"/>
<g fill="#fff"><path d="M96 170a30 30 0 0 1 30-30 42 42 0 0 1 80-6 34 34 0 0 1 40 36z" opacity=".85"/><path d="M1190 130a24 24 0 0 1 24-24 34 34 0 0 1 64-5 28 28 0 0 1 32 29z" opacity=".7"/></g>
<g transform="rotate(-5 230 330)"><rect x="126" y="238" width="216" height="204" rx="8" fill="#0A1A3E" opacity=".28"/><path d="M116 226h216v160l-40 44H116z" fill="#FFD66B"/><path d="M332 386h-40v44z" fill="#E0AE36"/><g fill="none" stroke="#8A5E00" stroke-width="7" stroke-linecap="round"><path d="M142 268h160M142 302h132M142 336h148"/><path d="M142 378q14-20 28 0t28 0 28 0" stroke="#D93A2B"/></g></g>
<g transform="rotate(5 1210 420)"><rect x="1112" y="262" width="232" height="300" rx="14" fill="#0A1A3E" opacity=".28"/><rect x="1100" y="248" width="232" height="300" rx="14" fill="#fff"/><text x="${ar ? 1124 : 1308}" y="296" ${ar ? '' : 'direction="rtl"'} font-family="var(--font)" font-weight="700" font-size="23" fill="#141B30">${story[o].t}</text>${[182, 160, 182, 140, 182, 170, 96].map((w, i) => `<rect x="${ar ? 1124 : 1308 - w}" y="${322 + i * 26}" width="${w}" height="9" rx="4.5" fill="${i === 1 ? '#0B57D0' : '#CBD5E6'}"/>`).join('')}</g>
<rect x="386" y="96" width="700" height="620" rx="24" fill="#0A1A3E" opacity=".3"/><rect x="370" y="78" width="700" height="620" rx="24" fill="#fff"/><path d="M370 134v-32a24 24 0 0 1 24-24h652a24 24 0 0 1 24 24v32z" fill="#E4EEFE"/><g fill="#0B57D0"><circle cx="400" cy="106" r="7"/><circle cx="423" cy="106" r="7" opacity=".6"/><circle cx="446" cy="106" r="7" opacity=".3"/></g><rect x="590" y="90" width="260" height="32" rx="16" fill="#fff"/><text x="720" y="112" text-anchor="middle" font-family="var(--font)" font-weight="500" font-size="17" fill="#141B30">mnfz.app</text>
<g transform="translate(${ar ? 1000 : 370} 134)"><path d="M0 0h70v570H0z" fill="#F4F8FF"/><rect x="13" y="16" width="44" height="44" rx="14" fill="#0B57D0"/><path d="M35 28v20M25 38h20" stroke="#fff" stroke-width="3.5" stroke-linecap="round"/><g fill="none" stroke="#5A6A8A" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"><path d="M24 104l11-10 11 10v15H24zM25 150h16a4 4 0 0 1 4 4v18H29a4 4 0 0 1-4-4zM31 206a4 4 0 0 1 8 0v9a4 4 0 0 1-8 0zM26 214a9 9 0 0 0 18 0M35 224v5"/></g></g>
<g font-family="var(--font)" fill="#141B30"><text x="${tx}" y="198" ${an} font-weight="700" font-size="34" ${ar ? 'transform="translate(-54 0)"' : 'transform="translate(-22 0)"'}>${story[l].t}</text>${spoken(l, ar ? 412 : 484, ar ? 964 : 1034, 256, 46)}</g>${(ar ? [[552, 336], [420, 364], [500, 392], [300, 420]] : [[540, 384], [440, 412]]).map(([w, y]) => `<rect x="${ar ? 964 - w : 484}" y="${y}" width="${w}" height="10" rx="5" fill="#DCE4F0"/>`).join('')}
<path d="M0 600q240-90 520-34t500-10 420 14v90H0z" fill="url(#h3)"/>
<rect x="452" y="468" width="536" height="96" rx="48" fill="#0A1A3E" opacity=".35"/><rect x="452" y="454" width="536" height="96" rx="48" fill="#141B30"/><circle cx="502" cy="502" r="32" fill="#fff"/><path d="M493 486v32l25-16z" fill="#0B57D0"/>
<g>${[18, 34, 52, 28, 44, 62, 40, 24, 50, 34, 56, 30, 20, 44, 26, 38, 54, 30, 42, 22, 34, 18].map((h, i) => `<rect class="${i < 10 ? 'beat' : ''}" style="animation-delay:-${(i * .37 % 1.2).toFixed(2)}s" x="${558 + i * 18}" y="${502 - h / 2}" width="9" height="${h}" rx="4.5" fill="${i < 10 ? '#8DB8F7' : '#46506B'}"/>`).join('')}</g>
<use href="#bot" x="${ar ? 446 : 880}" y="-56" width="150" height="163" style="--wave:#FFD66B"/></svg>`;
};

const tileArt = {
  listen: `<svg viewBox="0 0 560 220" aria-hidden="true"><circle cx="92" cy="110" r="62" fill="#fff"/><path d="M74 78v64l50-32z" fill="#0B57D0"/>${[60, 110, 160, 96, 140, 190, 120, 74, 150, 104, 60, 90, 44].map((h, i) => `<rect x="${186 + i * 28}" y="${110 - h / 2}" width="15" height="${h}" rx="7.5" fill="${i < 7 ? '#FFD66B' : '#6FA5F5'}"/>`).join('')}</svg>`,
  notes: `<svg viewBox="0 0 400 220" aria-hidden="true"><rect x="52" y="22" width="220" height="230" rx="12" fill="#B98613" opacity=".45"/><rect x="40" y="10" width="220" height="240" rx="12" fill="#fff"/>${lines(64, 40, [100], 0, '#141B30')}${lines(64, 72, [170, 150, 172, 130, 160], 26, '#CBD5E6')}<rect x="58" y="92" width="166" height="22" rx="6" fill="#0B57D0" opacity=".22"/><path d="M64 160q50 12 130 0" fill="none" stroke="#D93A2B" stroke-width="6" stroke-linecap="round"/><g transform="rotate(6 290 120)"><path d="M228 66h132v90l-28 30H228z" fill="#0B57D0"/><path d="M360 156h-28v30z" fill="#0A3E99"/><path d="M248 94h88M248 118h70M248 142h80" stroke="#fff" stroke-width="7" stroke-linecap="round"/></g></svg>`,
  voice: `<svg viewBox="0 0 400 220" aria-hidden="true"><g fill="none" stroke="#6FA5F5" stroke-width="14" stroke-linecap="round"><path d="M288 56a90 90 0 0 1 0 108"/><path d="M324 30a138 138 0 0 1 0 160" opacity=".6"/><path d="M112 56a90 90 0 0 0 0 108"/><path d="M76 30a138 138 0 0 0 0 160" opacity=".6"/><path d="M148 104a52 52 0 0 0 104 0M200 158v34M168 196h64" stroke="#fff" stroke-width="10"/></g><rect x="166" y="12" width="68" height="122" rx="34" fill="#FFD66B"/><path d="M200 12a34 34 0 0 1 34 34v54a34 34 0 0 1-34 34z" fill="#EDB93F"/><path d="M182 52h36M182 74h36" stroke="#8A5E00" stroke-width="6" stroke-linecap="round"/></svg>`,
  ai: `<svg viewBox="0 0 560 220" aria-hidden="true"><defs>${bot}</defs><path d="M250 18h250a26 26 0 0 1 26 26v64a26 26 0 0 1-26 26H262l-38 32V44a26 26 0 0 1 26-26z" fill="#fff"/>${lines(254, 50, [226, 180, 206], 25, '#0B57D0')}<rect x="308" y="158" width="194" height="56" rx="24" fill="#0B57D0"/>${lines(334, 182, [140], 0, '#fff')}<use href="#bot" x="26" y="22" width="188" height="204" style="--wave:#0B57D0"/></svg>`,
};
const tiles = (l, L) => `<div class="tiles">${[
  ['blue', tileArt.listen, L('Listen word by word', 'استمع كلمة بكلمة'), L('Click a word and the reader speaks from there, lighting up each word as it goes.', 'انقر على كلمة ليبدأ القارئ منها، وتُضاء كل كلمة عند نطقها.')],
  ['sun', tileArt.notes, L('Keep notes on the page', 'دوّن على الصفحة'), L('Highlight, draw and write notes. The original PDF is never changed.', 'ظلّل وارسم واكتب ملاحظاتك. ولا يتغير ملف PDF الأصلي أبداً.')],
  ['deep', tileArt.voice, L('Read in your own voice', 'اقرأ بصوتك'), L('Record a short sample and hear your books in it. Only use a voice you have permission to use.', 'سجّل عيّنة قصيرة واستمع إلى كتبك بها. لا تستخدم إلا صوتاً لديك إذن باستخدامه.')],
  ['sky', tileArt.ai, L('Work with an AI assistant', 'اعمل مع مساعد ذكي'), L('Connect an assistant you already use so it can help with the book in front of you.', 'اربط مساعداً تستخدمه بالفعل ليساعدك في الكتاب الذي أمامك.')],
].map(([c, art, t, d]) => `<section class="tile ${c}">${art}<h3>${t}</h3><p>${d}</p></section>`).join('')}</div>`;

const T = (en, ar) => ({ en, ar });
const ui = {
  menu: T('Main', 'الرئيسية'), skip: T('Skip to content', 'انتقل إلى المحتوى'),
  open: T('Open the reader', 'افتح القارئ'), src: T('Source code', 'الشيفرة المصدرية'),
  tech: T('Mnfz Labs', 'مختبرات منفذ'), org: T('Mnfz Foundation', 'مؤسسة منفذ'), 
};

const poster = (h, p, actions, scene) => `<section class="poster"><div class="wrap"><h1>${h}</h1><p class="lead">${p}</p><div class="acts">${actions}</div></div>${scene}</section>`;
const icon = (d) => `<svg class="ico" viewBox="0 0 48 48" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
const head = (h, p) => `<section class="top"><div class="wrap"><h1>${h}</h1><p class="lead">${p}</p></div></section>`;
const btn = (href, t, k = '') => `<a class="btn ${k}" href="${href}">${t}</a>`;
const rows = (xs) => `<dl class="rows${xs.length === 3 ? ' three' : ''}">${xs.map(([a, b]) => `<div><dt>${a}</dt><dd>${b}</dd></div>`).join('')}</dl>`;
const band = (cls, body) => `<section class="band ${cls}"><div class="wrap">${body}</div></section>`;

const closing = (l, h, p) => `<section class="closing"><div class="wrap"><div><h2>${h}</h2><p class="lead">${p}</p><div class="acts">${btn(home(l, 'contact/'), l === 'ar' ? 'تواصل معنا' : 'Contact us')}</div></div><svg viewBox="0 0 420 300" aria-hidden="true"><defs>${bot}</defs><ellipse cx="196" cy="280" rx="130" ry="14" fill="#B98613" opacity=".5"/><use href="#bot" x="70" y="0" width="264" height="287" style="--wave:#0B57D0"/></svg></div></section>`;

const foundation = (l, L) => `<section class="found"><div class="wrap split"><div class="say"><h2>${L('Meet the Mnfz Foundation', 'تعرّف على مؤسسة منفذ')}</h2><p class="lead">${L('Some questions matter to everyone, whoever builds the technology. The Foundation works on bringing research to more people and on keeping AI safe. It has its own website.', 'بعض الأسئلة تهم الجميع، أياً كان من يبني التقنية. تعمل المؤسسة على إيصال الأبحاث إلى عدد أكبر من الناس وعلى إبقاء الذكاء الاصطناعي آمناً، ولها موقعها الخاص.')}</p><div class="acts">${btn(`https://mnfz.org${home(l)}`, L('Visit the Foundation', 'زر موقع المؤسسة'), 'white')}</div></div>${orgScene}</div></section>`;

const family = (l, me) => {
  const L = (en, ar) => l === 'en' ? en : ar;
  const items = [
    ['app', READER, 'mnfz.app', L('The reader', 'القارئ'), L('Open a PDF, listen to it word by word, and keep notes on the page.', 'افتح ملف PDF، واستمع إليه كلمة بكلمة، واحتفظ بملاحظاتك على الصفحة.')],
    ['tech', `https://mnfz.tech/${l === 'ar' ? 'ar/' : ''}`, 'mnfz.tech', ui.tech[l], L('Our parent organization. It builds products and offers technology services.', 'مؤسستنا الأم. تبني المنتجات وتقدم الخدمات التقنية.')],
    ['org', `https://mnfz.org/${l === 'ar' ? 'ar/' : ''}`, 'mnfz.org', ui.org[l], L('It works to bring research to more people and to keep AI safe.', 'تعمل على إيصال الأبحاث إلى عدد أكبر من الناس وعلى إبقاء الذكاء الاصطناعي آمناً.')],
  ].filter(i => i[0] !== me);
  return `<div class="family">${items.map(([k, u, d, n, t]) => `<a class="fam ${k}" href="${u}"><span class="dom" dir="ltr">${d}</span><strong>${n}</strong><span>${t}</span></a>`).join('')}</div>`;
};

// Draft list. Each one is something the Mnfz reader already does, so none is an empty promise.
const services = [
  ['<path d="M8 12a5 5 0 0 1 5-5h22a5 5 0 0 1 5 5v15a5 5 0 0 1-5 5H22l-9 8v-8a5 5 0 0 1-5-5z"/><path d="M17 17h14M17 24h8"/>',
    T('AI assistants', 'المساعدات الذكية'),
    T('Assistants that work with your documents and tools, and do only what you allow.', 'مساعدات تعمل مع مستنداتك وأدواتك، ولا تفعل إلا ما تسمح به.'),
    T('We connect AI to the material people already use. You choose what it can see, and you can switch it off.', 'نربط الذكاء الاصطناعي بالمواد التي يستخدمها الناس بالفعل. أنت تختار ما يراه، ويمكنك إيقافه.')],
  ['<path d="M7 20v8M15 13v22M24 6v36M33 13v22M41 20v8"/>',
    T('Voice and speech', 'الصوت والكلام'),
    T('Natural reading voices in English and Arabic for apps, websites and documents.', 'أصوات قراءة طبيعية بالعربية والإنجليزية للتطبيقات والمواقع والمستندات.'),
    T('We turn text into speech, light up the words as they are spoken, and build custom voices with the speaker’s permission.', 'نحوّل النص إلى كلام، ونُضيء الكلمات عند نطقها، ونبني أصواتاً خاصة بإذن أصحابها.')],
  ['<path d="M12 5h17l9 9v29H12z"/><path d="M29 5v9h9M19 24h12M19 32h12"/>',
    T('Documents and knowledge', 'المستندات والمعرفة'),
    T('PDFs and papers that people can search, listen to and discuss.', 'ملفات PDF وأوراق بحثية يمكن البحث فيها والاستماع إليها ومناقشتها.'),
    T('We take long documents and make them easy to work with, while keeping every note tied to its place on the page.', 'نجعل المستندات الطويلة سهلة الاستخدام، مع بقاء كل ملاحظة مرتبطة بموضعها على الصفحة.')],
  ['<rect x="5" y="8" width="38" height="28" rx="4"/><path d="M5 17h38M17 43h14M24 36v7"/>',
    T('Websites and apps', 'المواقع والتطبيقات'),
    T('Clear, fast software for the web, Mac and Windows.', 'برامج واضحة وسريعة للويب وأجهزة Mac وWindows.'),
    T('We design and build the whole product, from the first screen to the servers behind it. We make browser extensions too.', 'نصمم المنتج كاملاً ونبنيه، من أول شاشة إلى الخوادم التي خلفها. ونطوّر إضافات المتصفح أيضاً.')],
  ['<circle cx="24" cy="24" r="18"/><path d="M6 24h36M24 6c12 11 12 25 0 36M24 6c-12 11-12 25 0 36"/>',
    T('Arabic and English products', 'منتجات بالعربية والإنجليزية'),
    T('Products that feel natural in both languages, not translated at the end.', 'منتجات طبيعية باللغتين، لا تُترجم في آخر لحظة.'),
    T('We plan right-to-left layouts, Arabic type and Arabic speech from the start.', 'نخطط لاتجاه الكتابة من اليمين إلى اليسار وللخط العربي والنطق العربي منذ البداية.')],
  ['<rect x="9" y="21" width="30" height="21" rx="4"/><path d="M15 21v-6a9 9 0 0 1 18 0v6M24 29v5"/>',
    T('Private and offline AI', 'ذكاء اصطناعي خاص ودون إنترنت'),
    T('AI that runs on your own computers, so sensitive files stay with you.', 'ذكاء اصطناعي يعمل على أجهزتك، فتبقى ملفاتك الحساسة لديك.'),
    T('We build software that keeps working without the internet, for people who cannot send their documents to a cloud service.', 'نبني برامج تعمل دون إنترنت، لمن لا يستطيع إرسال مستنداته إلى خدمة سحابية.')],
];
const themes = [
  [T('Knowledge that reaches people', 'معرفة تصل إلى الناس'), [
    [T('Research accessibility', 'إتاحة الأبحاث'),
      T('Making research easier to find, read, hear and understand, whatever a person’s language, ability or background.', 'تسهيل العثور على الأبحاث وقراءتها والاستماع إليها وفهمها، مهما كانت لغة القارئ أو قدراته أو خلفيته.'),
      T('What stops people from using research that is already published?', 'ما الذي يمنع الناس من الاستفادة من أبحاث منشورة بالفعل؟')],
    [T('Research mobilization', 'نقل الأبحاث إلى التطبيق'),
      T('Helping findings move out of papers and into the hands of people who can act on them.', 'مساعدة النتائج على الخروج من الأوراق إلى أيدي من يستطيعون العمل بها.'),
      T('How can a finding reach the people it could help while it is still useful to them?', 'كيف تصل النتيجة إلى من قد تفيدهم وهي لا تزال مفيدة لهم؟')],
    [T('AI for discovery', 'الذكاء الاصطناعي من أجل الاكتشاف'),
      T('Using AI to work through what is known, connect findings across fields and suggest what to look at next.', 'استخدام الذكاء الاصطناعي لاستيعاب ما هو معروف، وربط النتائج بين المجالات، واقتراح ما يستحق البحث بعد ذلك.'),
      T('Can AI point researchers to connections they would otherwise miss?', 'هل يستطيع الذكاء الاصطناعي أن يدلّ الباحثين على روابط قد تفوتهم؟')],
  ]],
  [T('AI that people can trust', 'ذكاء اصطناعي يستحق الثقة'), [
    [T('AI safety', 'سلامة الذكاء الاصطناعي'),
      T('Understanding how AI systems fail, mislead or cause harm, and how to prevent it.', 'فهم كيف تخطئ أنظمة الذكاء الاصطناعي أو تضلل أو تسبب الضرر، وكيف نمنع ذلك.'),
      T('How can we find a harmful failure before it reaches people?', 'كيف نكتشف الخلل الضار قبل أن يصل إلى الناس؟')],
    [T('AI alignment', 'مواءمة الذكاء الاصطناعي'),
      T('Keeping AI systems true to what people actually intend and value.', 'إبقاء أنظمة الذكاء الاصطناعي ملتزمة بما يقصده الناس فعلاً وبقيمهم.'),
      T('How can we tell whether a system is following our intent or only our words?', 'كيف نعرف أن النظام يتبع قصدنا لا كلماتنا فحسب؟')],
    [T('AI security', 'أمن الذكاء الاصطناعي'),
      T('Protecting AI systems, and the people and data behind them, from attack and misuse.', 'حماية أنظمة الذكاء الاصطناعي، ومن وراءها من أشخاص وبيانات، من الهجمات وسوء الاستخدام.'),
      T('How can an AI assistant read untrusted material without being taken over by it?', 'كيف يقرأ المساعد الذكي مواد غير موثوقة دون أن تسيطر عليه؟')],
  ]],
];
// What the technology side is researching. Every "today" line is something the app already does.
const topics = [
  [T('Voices you can follow', 'أصوات يمكنك متابعتها'),
    T('How can a voice stay in step with the exact word on the page, in English and in Arabic?', 'كيف يبقى الصوت متوافقاً مع الكلمة نفسها على الصفحة، بالعربية والإنجليزية؟'),
    T('The app lights up each word as it is spoken.', 'يُضيء التطبيق كل كلمة عند نطقها.')],
  [T('Documents in Arabic', 'المستندات العربية'),
    T('How can software read Arabic pages, with their joined letters and right-to-left lines, as well as English ones?', 'كيف تقرأ البرامج الصفحات العربية، بحروفها المتصلة وسطورها من اليمين إلى اليسار، بجودة قراءتها للإنجليزية؟'),
    T('The app reads Arabic and English PDFs aloud.', 'يقرأ التطبيق ملفات PDF العربية والإنجليزية بصوت مسموع.')],
  [T('Assistants with limits', 'مساعدات لها حدود'),
    T('How can an AI assistant be useful while people stay in control of what it sees and does?', 'كيف يكون المساعد الذكي مفيداً مع بقاء التحكم فيما يراه ويفعله بيد الناس؟'),
    T('You choose which assistant to connect to your book.', 'أنت تختار المساعد الذي تربطه بكتابك.')],
  [T('AI on your own computer', 'ذكاء اصطناعي على جهازك'),
    T('How much can AI do without sending your files anywhere?', 'ما الذي يستطيع الذكاء الاصطناعي فعله دون إرسال ملفاتك إلى أي مكان؟'),
    T('The desktop app reads aloud without the internet.', 'يقرأ تطبيق سطح المكتب بصوت مسموع دون إنترنت.')],
];
const topicRows = (l) => `<div class="topics">${topics.map(([n, q, d]) => `<section><h3>${n[l]}</h3><p class="ask">${q[l]}</p><p><strong>${l === 'ar' ? 'اليوم:' : 'Today:'}</strong> ${d[l]}</p></section>`).join('')}</div>`;
const [[, [access, move, find]], [, safety]] = themes;
const areas = [
  ['access', 'blue', access[0], access[1]], ['move', 'sun', move[0], move[1]], ['find', 'deep', find[0], find[1]],
  ['safe', 'sky', T('Safe and trustworthy AI', 'ذكاء اصطناعي آمن وجدير بالثقة'), T('Working on AI safety, alignment and security, so that people can rely on the tools that bring them knowledge.', 'العمل على سلامة الذكاء الاصطناعي ومواءمته وأمنه، ليعتمد الناس على الأدوات التي توصل إليهم المعرفة.')],
];
const areaTiles = (l) => `<div class="tiles even">${areas.map(([k, c, n, d]) => `<section class="tile ${c}">${areaArt[k]}<h3>${n[l]}</h3><p>${d[l]}</p></section>`).join('')}</div>`;
const home = (l, p = '') => `${l === 'ar' ? '/ar/' : '/'}${p}`;

const sites = {
  tech: {
    host: 'mnfz.tech', top: '#0B57D0',
    nav: [['', T('Home', 'الرئيسية')], ['products', T('Products', 'المنتجات')], ['services', T('Services', 'الخدمات')], ['research', T('Research', 'الأبحاث')], ['about', T('About', 'من نحن')], ['contact', T('Contact', 'تواصل معنا')]],
    across: ['https://mnfz.org', T('Foundation', 'المؤسسة')],
    pages: {
      '': {
        title: T('Mnfz, the app is now open to everyone', 'منفذ، التطبيق متاح الآن للجميع'),
        desc: T('Hear any PDF read aloud in English or Arabic with the free Mnfz app, and see the technology services Mnfz offers.', 'استمع إلى ملفات PDF بالعربية أو الإنجليزية مع تطبيق منفذ المجاني، وتعرّف على الخدمات التقنية التي تقدمها منفذ.'),
        body: (l, L) => poster(L('The Mnfz app is now open to everyone', 'تطبيق منفذ متاح الآن للجميع'),
          L('Open a PDF and hear it read aloud in English or Arabic, word by word. It is free and works in your browser.', 'افتح ملف PDF واستمع إليه بالعربية أو الإنجليزية، كلمة بكلمة. مجاني ويعمل في متصفحك.'),
          btn(READER, L('Open the Mnfz app', 'افتح تطبيق منفذ'), 'white') + btn('#app', L('See what it does', 'شاهد ما يقدمه'), 'line'), appScene(l))
          + band('white', `<div class="intro" id="app"><h2>${L('Your books, read aloud and kept in order', 'كتبك مسموعة ومرتّبة')}</h2><p class="lead">${L('Mnfz is a calm place to read, listen and take notes. Use it in your browser, or get the desktop app for Mac and Windows.', 'منفذ مكان هادئ للقراءة والاستماع وتدوين الملاحظات. استخدمه في متصفحك، أو نزّل تطبيق سطح المكتب لأجهزة Mac وWindows.')}</p></div>${tiles(l, L)}<div class="acts">${btn(READER, L('Open the Mnfz app', 'افتح تطبيق منفذ'))}${btn(DESKTOP, L('Get the desktop app', 'نزّل تطبيق سطح المكتب'), 'ghost')}</div>`)
          + `<section class="work"><div class="wrap"><div class="intro"><h2>${L('We also build technology for you', 'ونبني التقنية لك أيضاً')}</h2><p class="lead">${L('Mnfz Labs works on research and development for AI, voice and the web. We design and build technology that works as well in Arabic as it does in English.', 'تعمل مختبرات منفذ على البحث والتطوير في الذكاء الاصطناعي والصوت والويب. نصمم ونبني تقنيات تعمل بالعربية بالجودة نفسها التي تعمل بها بالإنجليزية.')}</p></div><ul class="svc">${services.map(([d, n, t]) => `<li>${icon(d)}<h3>${n[l]}</h3><p>${t[l]}</p></li>`).join('')}</ul><div class="acts">${btn(home(l, 'services/'), L('See our services', 'تعرّف على خدماتنا'), 'white')}${btn(home(l, 'contact/'), L('Tell us what you need', 'أخبرنا بما تحتاجه'), 'line')}</div></div></section>`
          + band('white', `<div class="intro"><h2>${L('Research that ends up in your hands', 'أبحاث تصل إلى يديك')}</h2><p class="lead">${L('We study a problem, build something that helps, and put it in the app for people to use.', 'ندرس المشكلة، ونبني ما يساعد على حلها، ثم نضعه في التطبيق ليستخدمه الناس.')}</p></div>${topicRows(l)}<div class="acts">${btn(home(l, 'research/'), L('More about our research', 'المزيد عن أبحاثنا'), 'ghost')}</div>`)
          + foundation(l, L)
          + closing(l, L('Have something in mind?', 'هل لديك فكرة؟'), L('Tell us what you are trying to do and who it is for.', 'أخبرنا بما تريد إنجازه ولمن.')),
      },
      services: {
        title: T('Services', 'الخدمات'), desc: T('AI assistants, voice, documents, websites and apps, bilingual products, and private AI.', 'المساعدات الذكية والصوت والمستندات والمواقع والتطبيقات والمنتجات ثنائية اللغة والذكاء الاصطناعي الخاص.'),
        body: (l, L) => poster(L('We design and build AI, voice and web technology', 'نصمم ونبني تقنيات الذكاء الاصطناعي والصوت والويب'), L('We help people and organizations turn an idea into working technology.', 'نساعد الأفراد والمؤسسات على تحويل الفكرة إلى تقنية تعمل.'), btn(home(l, 'contact/'), L('Tell us what you need', 'أخبرنا بما تحتاجه'), 'white'), techScene)
          + band('white', `<div class="long">${services.map(([d, n, t, m]) => `<section>${icon(d)}<div><h2>${n[l]}</h2><p><strong>${t[l]}</strong></p><p>${m[l]}</p></div></section>`).join('')}</div>`)
          + closing(l, L('Not sure which one you need?', 'لست متأكداً مما تحتاجه؟'), L('Describe the problem in your own words. We will tell you whether we can help.', 'صف المشكلة بكلماتك، وسنخبرك إن كان بإمكاننا المساعدة.')),
      },
      research: {
        title: T('Research', 'الأبحاث'), desc: T('What Mnfz is researching: speech, Arabic documents, AI assistants and AI that runs on your own computer.', 'ما تبحث فيه منفذ: الكلام والمستندات العربية والمساعدات الذكية والذكاء الاصطناعي الذي يعمل على جهازك.'),
        body: (l, L) => head(L('Research that ends up in your hands', 'أبحاث تصل إلى يديك'), L('We study a problem, build something that helps, and put it in the app for people to use. These are the questions we are working on.', 'ندرس المشكلة، ونبني ما يساعد على حلها، ثم نضعه في التطبيق ليستخدمه الناس. هذه هي الأسئلة التي نعمل عليها.'))
          + band('white', topicRows(l))
          + band('tint', `<div class="text"><h2>${L('See it for yourself', 'اطّلع بنفسك')}</h2><p>${L(`We have not published any papers yet. For now, the work is in the app, and its <a href="${REPO}">source code</a> is public.`, `لم ننشر أوراقاً بحثية بعد. أما الآن فتجد العمل في التطبيق، و<a href="${REPO}">شيفرته المصدرية</a> منشورة للجميع.`)}</p><div class="acts">${btn(READER, L('Open the Mnfz app', 'افتح تطبيق منفذ'))}</div></div>`)
          + foundation(l, L),
      },
      products: {
        title: T('Products', 'المنتجات'), desc: T('What the Mnfz reader does and where you can use it.', 'ما يقدمه قارئ منفذ وأين يمكنك استخدامه.'),
        body: (l, L) => head(L('The Mnfz reader', 'قارئ منفذ'), L('A calm place to read, hear and take notes on PDFs. It is free and works in English and Arabic.', 'مكان هادئ لقراءة ملفات PDF والاستماع إليها وتدوين الملاحظات عليها. مجاني ويعمل بالعربية والإنجليزية.'))
          + band('tint', `<div class="solo">${readerScene}</div>`)
          + band('white', `<h2>${L('What you can do with it', 'ماذا يمكنك أن تفعل به')}</h2>${tiles(l, L)}`)
          + band('deep', `<h2>${L('Where it runs', 'أين يعمل')}</h2>` + rows([
            [L('In your browser', 'في متصفحك'), L('Nothing to install. PDFs are processed on our servers, so you need the internet.', 'لا حاجة إلى التثبيت. تُعالج ملفات PDF على خوادمنا، لذلك تحتاج إلى الإنترنت.')],
            [L('On a Mac', 'على Mac'), L('Works offline. Needs Apple silicon and macOS 15 or later.', 'يعمل دون إنترنت. يحتاج إلى معالج Apple وmacOS 15 أو أحدث.')],
            [L('On Windows', 'على Windows'), L('Works offline on 64-bit Intel or AMD computers with Windows 11. This version is an unsigned preview.', 'يعمل دون إنترنت على أجهزة Intel أو AMD ‏64-بت مع Windows 11. هذا الإصدار تجريبي وغير موقّع.')],
          ]) + `<div class="acts">${btn(READER, ui.open[l], 'white')}${btn(DESKTOP, L('Get the desktop app', 'نزّل تطبيق سطح المكتب'), 'line')}</div>`),
      },
      about: {
        title: T('About', 'من نحن'), desc: T('What Mnfz means and how its organizations fit together.', 'معنى اسم منفذ وكيف ترتبط مؤسساته.'),
        body: (l, L) => head(L('Mnfz means a way through', 'منفذ يعني طريقاً للعبور'), L('The name is the Arabic word منفذ: an opening, or a passage to the other side.', 'المنفذ هو الفتحة التي يُعبر منها إلى الجانب الآخر، ومنها جاء اسمنا.'))
          + band('cream', `<div class="text"><p>${L('Mnfz Labs does research and development. Good technology is a way through: it takes something difficult and makes it possible. That is the work we do, for our own products and for others.', 'تعمل مختبرات منفذ على البحث والتطوير. والتقنية الجيدة منفذ: تأخذ ما هو صعب وتجعله ممكناً. هذا هو عملنا، في منتجاتنا ومع غيرنا.')}</p><p>${L('We started with a reader, because so much of what people need is locked in long documents. What we learned about speech, Arabic, documents and AI now shapes the services we offer.', 'بدأنا بقارئ لأن كثيراً مما يحتاجه الناس محفوظ في مستندات طويلة. وما تعلمناه عن الصوت واللغة العربية والمستندات والذكاء الاصطناعي يشكّل اليوم الخدمات التي نقدمها.')}</p><p>${L('Mnfz was created by Abdelrhman Rayis.', 'أسّس منفذ <bdi>Abdelrhman Rayis</bdi>.')}</p></div>`)
          + band('tint', `<h2>${L('How we work', 'كيف نعمل')}</h2>` + rows([
            [L('Plain and usable', 'واضح وسهل الاستخدام'), L('We build for the person using the software, and we keep the screens calm.', 'نبني لمن سيستخدم البرنامج، ونحافظ على هدوء الشاشات.')],
            [L('Two languages from the start', 'لغتان منذ البداية'), L('English and Arabic each get their own voices, layouts and testing.', 'لكل من العربية والإنجليزية أصواتها وتصميمها واختباراتها.')],
            [L('Your data stays yours', 'بياناتك ملك لك'), L('Where a job can be done on your own computer, we can build it that way.', 'إذا أمكن إنجاز العمل على جهازك، يمكننا أن نبنيه بهذه الطريقة.')],
            [L('Work you can inspect', 'عمل يمكنك فحصه'), L(`The reader’s <a href="${REPO}">source code</a> is public under the MIT license, so you can see how we build.`, `<a href="${REPO}">الشيفرة المصدرية</a> للقارئ منشورة للجميع برخصة MIT، فيمكنك أن ترى كيف نبني.`)],
          ]))
          + band('deep', `<h2>${L('The rest of Mnfz', 'بقية منفذ')}</h2>${family(l, 'tech')}`),
      },
      contact: contact('tech'),
      privacy: privacy('tech'),
    },
  },
  org: {
    host: 'mnfz.org', top: '#071230',
    nav: [['', T('Home', 'الرئيسية')], ['mission', T('Mission', 'رسالتنا')], ['work', T('Our work', 'عملنا')], ['contact', T('Contact', 'تواصل معنا')]],
    across: ['https://mnfz.tech', T('Labs', 'المختبرات')],
    moved: { research: 'work', about: 'mission' },
    pages: {
      '': {
        title: T('Mnfz Foundation', 'مؤسسة منفذ'),
        desc: T('Mnfz Foundation works on research accessibility and mobilization, AI for discovery, and AI safety, alignment and security.', 'تعمل مؤسسة منفذ على إتاحة الأبحاث ونقلها إلى التطبيق، والذكاء الاصطناعي من أجل الاكتشاف، وسلامة الذكاء الاصطناعي ومواءمته وأمنه.'),
        body: (l, L) => `<section class="poster"><div class="wrap">${mark('org', l, 'dark', 'h1')}<p class="motto">${L('Opening the way to scientific discovery', 'نفتح الطريق أمام الاكتشاف العلمي')}</p><div class="acts">${btn(home(l, 'work/'), L('See our work', 'تعرّف على عملنا'), 'white')}${btn(home(l, 'mission/'), L('Read our mission', 'اقرأ رسالتنا'), 'line')}</div></div>${orgWide}</section>`
          + band('cream', `<div class="lay"><p class="state">${L('Our mission is to help AI and other new technologies bring knowledge to more people, safely.', 'رسالتنا أن نساعد الذكاء الاصطناعي والتقنيات الجديدة على إيصال المعرفة إلى عدد أكبر من الناس بأمان.')}</p><div class="big"><p>${L('More research is published than anyone can read, and much of it never reaches the people who could use it.', 'يُنشر من الأبحاث أكثر مما يستطيع أي شخص قراءته، وكثير منها لا يصل إلى من قد يستفيد منه.')}</p><p>${L('AI could change that, but only if it is safe and can be trusted. We work on both.', 'يمكن للذكاء الاصطناعي أن يغيّر ذلك، بشرط أن يكون آمناً وجديراً بالثقة. ونحن نعمل على الأمرين معاً.')}</p></div></div>`)
          + band('cream flush', `<div class="line"><h2>${L('Four areas of work', 'أربعة مجالات عمل')}</h2>${btn(home(l, 'work/'), L('The questions we are asking', 'الأسئلة التي نطرحها'), 'ghost')}</div>${areaTiles(l)}`)
          + `<section class="halves"><div class="blue"><h2>${L('Where we are today', 'أين نحن اليوم')}</h2><p>${L('The Foundation is just starting, and it has not published results yet. When it does, they will appear on this website.', 'المؤسسة في بدايتها، ولم تنشر نتائج بعد. وعندما تنشرها ستظهر على هذا الموقع.')}</p><p>${L('One thing you can use now is the free Mnfz app. It reads papers and books aloud in English and Arabic. It is made by our parent organization, Mnfz Labs.', 'ما يمكنك استخدامه الآن هو تطبيق منفذ المجاني، الذي يقرأ الأوراق البحثية والكتب بصوت مسموع بالعربية والإنجليزية. وتصنعه مؤسستنا الأم، مختبرات منفذ.')}</p><div class="acts">${btn(READER, L('Open the Mnfz app', 'افتح تطبيق منفذ'), 'white')}${btn(`https://mnfz.tech${home(l)}`, L('Visit mnfz.tech', 'زر mnfz.tech'), 'line')}</div></div><div class="sky">${readerScene}</div></section>`
          + band('paper', `<h2>${L('What we hold to', 'ما نلتزم به')}</h2>` + rows([
            [L('Every answer leads to its source', 'كل إجابة تقود إلى مصدرها'), L('A claim should take you to the page it came from, so you can check it yourself.', 'ينبغي أن يأخذك كل ادعاء إلى الصفحة التي جاء منها، لتتحقق منه بنفسك.')],
            [L('People make the judgment', 'الحكم للإنسان'), L('AI can read, sort and suggest. Deciding what is true stays with the researcher.', 'يمكن للذكاء الاصطناعي أن يقرأ ويرتب ويقترح. أما تقرير ما هو صحيح فيبقى للباحث.')],
            [L('Say what is not known', 'نقول ما لا نعرفه'), L('Limits, failed attempts and open questions belong in the record.', 'الحدود والمحاولات التي لم تنجح والأسئلة المفتوحة جزء من السجل العلمي.')],
            [L('Built for more than one language', 'أكثر من لغة واحدة'), L('Research tools should work in Arabic as well as they do in English.', 'ينبغي أن تعمل أدوات البحث بالعربية بالجودة نفسها التي تعمل بها بالإنجليزية.')],
          ]))
          + closing(l, L('Work with the Foundation', 'اعمل مع المؤسسة'), L('If your research could reach more people, or you work on making AI safe, we would like to hear from you.', 'إذا كان بحثك يستحق أن يصل إلى عدد أكبر من الناس، أو كنت تعمل على جعل الذكاء الاصطناعي آمناً، فيسعدنا أن نسمع منك.')),
      },
      work: {
        title: T('Our work', 'عملنا'), desc: T('Research accessibility and mobilization, AI for discovery, and AI safety, alignment and security.', 'إتاحة الأبحاث ونقلها إلى التطبيق، والذكاء الاصطناعي من أجل الاكتشاف، وسلامة الذكاء الاصطناعي ومواءمته وأمنه.'),
        body: (l, L) => head(L('The questions we are asking', 'الأسئلة التي نطرحها'), L('We are just starting. This is the work we are building the Foundation around. We have not published results yet. When we do, they will appear here.', 'نحن في البداية. هذا هو العمل الذي نبني المؤسسة حوله. لم ننشر نتائج بعد، وعندما ننشرها ستظهر هنا.'))
          + themes.map(([n, list], i) => band(i ? 'deep' : 'blue', `<h2>${n[l]}</h2>` + rows(list.map(([t, d, q]) => [t[l], `${d[l]}</dd><dd class="q">${q[l]}`])))).join('')
          + closing(l, L('Work with the Foundation', 'اعمل مع المؤسسة'), L('If you work on one of these questions, we would like to hear from you.', 'إذا كنت تعمل على أحد هذه الأسئلة، فيسعدنا أن نسمع منك.')),
      },
      mission: {
        title: T('Mission', 'رسالتنا'), desc: T('What Mnfz Foundation is for and how it relates to Mnfz.', 'هدف مؤسسة منفذ وعلاقتها بمنفذ.'),
        body: (l, L) => head(L('Our mission', 'رسالتنا'), L('To help AI and other new technologies bring knowledge to more people, safely.', 'أن نساعد الذكاء الاصطناعي والتقنيات الجديدة على إيصال المعرفة إلى عدد أكبر من الناس بأمان.'))
          + band('cream', `<div class="ledger"><section><h2>${L('Why it matters', 'لماذا يهمنا ذلك')}</h2><div class="big"><p>${L('A discovery helps only the people it reaches. Research can be hard to find, hard to read, or written in a language you do not speak. New AI tools could open it up. They could also mislead people, so making them safe is part of the same job.', 'لا يفيد الاكتشاف إلا من يصل إليه. قد يصعب العثور على الأبحاث أو قراءتها، أو تكون مكتوبة بلغة لا تتحدثها. يمكن لأدوات الذكاء الاصطناعي الجديدة أن تتيحها للناس، ويمكنها أيضاً أن تضللهم، لذلك فإن جعلها آمنة جزء من المهمة نفسها.')}</p></div></section><section><h2>${L('Why we are called Mnfz', 'لماذا اسمنا منفذ')}</h2><div class="big"><p>${L('Mnfz comes from the Arabic word منفذ, an opening or a way through. That is what we want research to be for more people.', 'المنفذ هو الفتحة التي يُعبر منها إلى الجانب الآخر. وهذا ما نريد أن تكونه الأبحاث لعدد أكبر من الناس.')}</p></div></section><section><h2>${L('How we relate to Mnfz', 'علاقتنا بمنفذ')}</h2><div class="big"><p>${L('Our parent organization, Mnfz Labs, builds products and offers technology services. The Foundation asks the questions that matter to everyone and studies what works.', 'تبني مؤسستنا الأم، مختبرات منفذ، المنتجات وتقدم الخدمات التقنية. أما مؤسسة منفذ فتطرح الأسئلة التي تهم الجميع وتدرس ما ينجح.')}</p><p>${L('Mnfz was created by Abdelrhman Rayis.', 'أسّس منفذ <bdi>Abdelrhman Rayis</bdi>.')}</p></div></section></div>`)
          + band('deep', `<h2>${L('The rest of Mnfz', 'بقية منفذ')}</h2>${family(l, 'org')}`),
      },
      contact: contact('org'),
      privacy: privacy('org'),
    },
  },
};

function contact(site) {
  return {
    title: T('Contact', 'تواصل معنا'), desc: T('How to reach Mnfz.', 'كيف تتواصل مع منفذ.'),
    body: (l, L) => head(L('Contact', 'تواصل معنا'), site === 'org' ? L('Tell us what you are studying, or how we could work together.', 'أخبرنا بما تدرسه، أو كيف يمكننا أن نعمل معاً.') : L('Ask about a service, suggest something or report a problem.', 'اسأل عن خدمة، أو اقترح شيئاً، أو أبلغ عن مشكلة.'))
      + band('cream', `<div class="reach"><div>
<p class="note good" id="sent" tabindex="-1" role="status"><strong>${L('Your message has been sent.', 'وصلت رسالتك إلينا.')}</strong> ${L('Thank you. We will reply to the email address you gave.', 'شكراً لك. سنرد على البريد الإلكتروني الذي كتبته.')}</p>
<p class="note" id="problem" tabindex="-1" role="alert"><strong>${L('We could not send your message.', 'تعذّر إرسال رسالتك.')}</strong> ${L('Please try again in a few minutes.', 'حاول مرة أخرى بعد بضع دقائق.')}</p>
<p class="note" id="invalid" tabindex="-1" role="alert"><strong>${L('Please check the form.', 'راجع النموذج من فضلك.')}</strong> ${L('We need your name, a complete email address and a message of up to 5,000 characters.', 'نحتاج إلى اسمك وبريد إلكتروني كامل ورسالة لا تزيد على 5000 حرف.')}</p>
<p class="note" id="busy" tabindex="-1" role="alert"><strong>${L('Too many messages at once.', 'رسائل كثيرة في وقت واحد.')}</strong> ${L('Please wait a minute and try again.', 'انتظر دقيقة ثم حاول مرة أخرى.')}</p>
<form class="write" method="post" action="/contact/send"><input type="hidden" name="lang" value="${l}">
<label for="name">${L('Your name', 'اسمك')}</label><input id="name" name="name" autocomplete="name" maxlength="100" required>
<label for="email">${L('Your email', 'بريدك الإلكتروني')}</label><input id="email" name="email" type="email" dir="ltr" autocomplete="email" maxlength="200" required>
<label for="message">${L('Your message', 'رسالتك')}</label><textarea id="message" name="message" rows="7" maxlength="5000" dir="auto" required></textarea>
<div class="trap" aria-hidden="true"><label for="website">Leave this empty</label><input id="website" name="website" tabindex="-1" autocomplete="off"></div>
<button class="btn" data-busy="${L('Sending…', 'جارٍ الإرسال…')}">${L('Send message', 'أرسل الرسالة')}</button>
<p class="small">${L('We use your details only to answer you.', 'نستخدم بياناتك للرد عليك فقط.')} <a href="${home(l, 'privacy/')}">${L('Privacy', 'الخصوصية')}</a></p></form></div>
<svg viewBox="0 0 420 330" aria-hidden="true"><defs>${bot}</defs><path d="M36 128h232v150H36z" fill="#0842A0" opacity=".25"/><path d="M24 116h232v150H24z" fill="#FFD66B"/><path d="M24 116l116 88 116-88z" fill="#EDB93F"/><path d="M24 116l116 82 116-82" fill="none" stroke="#8A5E00" stroke-width="5" stroke-linejoin="round"/><use href="#bot" x="190" y="60" width="220" height="239" style="--wave:#0B57D0"/></svg></div><script src="/site/contact.js?v=${v('contact-page.js')}" defer></script>`),
  };
}
function privacy() {
  return {
    title: T('Privacy', 'الخصوصية'), desc: T('What this website collects.', 'ما الذي يجمعه هذا الموقع.'),
    body: (l, L) => head(L('Privacy', 'الخصوصية'), L('This website has no accounts, no advertising and no tracking scripts.', 'لا يحتوي هذا الموقع على حسابات أو إعلانات أو أدوات تتبّع.'))
      + band('cream', `<div class="text"><h2>${L('This website', 'هذا الموقع')}</h2><p>${L('The pages set no cookies of their own, and their fonts and pictures come from this same site. Cloudflare delivers the pages and, like any web host, handles technical details such as your IP address to do that and to block abuse.', 'لا تضع الصفحات أي ملفات تعريف ارتباط خاصة بها، وتأتي خطوطها وصورها من الموقع نفسه. توصل Cloudflare الصفحات إليك، وتعالج لأجل ذلك ولمنع إساءة الاستخدام بيانات تقنية مثل عنوان IP، كأي جهة استضافة.')}</p><h2>${L('The contact form', 'نموذج التواصل')}</h2><p>${L('When you send a message, Cloudflare passes your name, email address and message to our Gmail inbox. We use them only to answer you. This website does not keep a copy. Your IP address is checked for a moment to stop spam and is not added to the message. Ask us in a message if you want us to delete your emails.', 'عندما ترسل رسالة، توصل Cloudflare اسمك وبريدك الإلكتروني ورسالتك إلى بريدنا في Gmail. نستخدمها للرد عليك فقط، ولا يحتفظ هذا الموقع بنسخة منها. يُفحص عنوان IP الخاص بك للحظة لمنع الرسائل المزعجة، ولا يُضاف إلى الرسالة. وإذا أردت أن نحذف رسائلك فاطلب ذلك في رسالة.')}</p><h2>${L('The Mnfz reader', 'قارئ منفذ')}</h2><p>${L(`The reader is a separate service that handles your PDFs and notes. Its own privacy page is inside the <a href="${READER}">reader</a>, under Privacy.`, `القارئ خدمة منفصلة تتعامل مع ملفاتك وملاحظاتك. تجد صفحة الخصوصية الخاصة به داخل <a href="${READER}">القارئ</a> تحت «الخصوصية».`)}</p><h2>${L('Links to other sites', 'روابط المواقع الأخرى')}</h2><p>${L('GitHub and other sites we link to have their own privacy rules.', 'لموقع GitHub والمواقع الأخرى التي نشير إليها قواعد خصوصية خاصة بها.')}</p></div>`),
  };
}

// The logo already says Mnfz, so only the second word goes under it. In Arabic the whole name does.
const mark = (site, l, tone, tag = 'span') => `<${tag} class="lock"><img src="/site/mark-${tone}.png" width="1000" height="376" alt="${l === 'ar' ? '' : 'Mnfz'}"><span>${l === 'ar' ? ui[site].ar : ui[site].en.replace('Mnfz ', '')}</span></${tag}>`;
function footer(site, l) {
  const L = (en, ar) => l === 'en' ? en : ar, at = (k) => home(l, k ? `${k}/` : '');
  const app = [[READER, L('Mnfz app', 'تطبيق منفذ')], [DESKTOP, L('Desktop app', 'تطبيق سطح المكتب')], [REPO, ui.src[l]]];
  const help = [[at('contact'), L('Contact', 'تواصل معنا')], [at('privacy'), L('Privacy', 'الخصوصية')]];
  return site === 'tech' ? [
    [L('Products', 'المنتجات'), [[at('products'), L('What the app does', 'ماذا يقدم التطبيق')], ...app]],
    [L('Work with us', 'اعمل معنا'), [[at('services'), L('Services', 'الخدمات')], [at('research'), L('Research', 'الأبحاث')]]],
    [L('Mnfz', 'منفذ'), [[at('about'), L('About', 'من نحن')], ...help]],
    [L('Foundation', 'المؤسسة'), [[`https://mnfz.org${home(l)}`, ui.org[l]], [`https://mnfz.org${home(l, 'mission/')}`, L('Mission', 'رسالتها')], [`https://mnfz.org${home(l, 'work/')}`, L('Its work', 'عملها')]]],
  ] : [
    [L('Foundation', 'المؤسسة'), [[at('mission'), L('Mission', 'رسالتنا')], [at('work'), L('Our work', 'عملنا')], ...help]],
    [L('Mnfz', 'منفذ'), [[`https://mnfz.tech${home(l)}`, ui.tech[l]], [READER, L('Mnfz app', 'تطبيق منفذ')]]],
  ];
}
function page(siteKey, slug, l) {
  const s = sites[siteKey], p = s.pages[slug] || notFound, L = (en, ar) => l === 'en' ? en : ar;
  const pre = l === 'ar' ? '/ar/' : '/', url = (k, lang = l) => `${lang === 'ar' ? '/ar/' : '/'}${k ? k + '/' : ''}`;
  const title = slug === '' ? p.title[l] : `${p.title[l]} | ${ui[siteKey][l]}`;
  const known = slug !== '404', other = l === 'en' ? 'ar' : 'en';
  return `<!doctype html>
<html lang="${l}" dir="${l === 'ar' ? 'rtl' : 'ltr'}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${title}</title><meta name="description" content="${p.desc[l]}"><meta name="theme-color" content="${s.top}">
${known ? `<link rel="canonical" href="https://${s.host}${url(slug)}"><link rel="alternate" hreflang="en" href="https://${s.host}${url(slug, 'en')}"><link rel="alternate" hreflang="ar" href="https://${s.host}${url(slug, 'ar')}"><link rel="alternate" hreflang="x-default" href="https://${s.host}${url(slug, 'en')}">
<meta property="og:title" content="${title}"><meta property="og:description" content="${p.desc[l]}"><meta property="og:url" content="https://${s.host}${url(slug)}"><meta property="og:image" content="https://${s.host}/site/share.png?v=${v(`share/${siteKey}.png`)}"><meta name="twitter:card" content="summary_large_image">` : '<meta name="robots" content="noindex">'}
<link rel="icon" href="/site/icon.svg" type="image/svg+xml"><link rel="preload" href="/site/google-sans.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/site/site.css?v=${v('site.css')}">
</head><body class="${siteKey} dusk"><a class="skip" href="#main">${ui.skip[l]}</a>
<header><div class="wrap bar${siteKey === 'org' && slug === '' ? ' bare' : ''}">${siteKey === 'org' && slug === '' ? '' : `<a class="home" href="${pre}">${mark(siteKey, l, 'dark')}</a>`}
<nav aria-label="${ui.menu[l]}">${s.nav.slice(1).map(([k, t]) => `<a href="${url(k)}"${k === slug ? ' aria-current="page"' : ''}>${t[l]}</a>`).join('')}<a class="across" href="${s.across[0]}${pre}">${s.across[1][l]}<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 9l6-6M4 3h5v5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></a><a class="lang" href="${url(known ? slug : '', other)}" lang="${other}" hreflang="${other}">${l === 'en' ? 'العربية' : 'English'}</a></nav></div></header>
<main id="main">${p.body(l, L)}</main>
<footer><div class="wrap foot"><div class="mark">${mark(siteKey, l, 'light')}</div>${footer(siteKey, l).map(([t, list]) => `<nav aria-label="${t}"><h2>${t}</h2>${list.map(([h, n]) => `<a href="${h}">${n}</a>`).join('')}</nav>`).join('')}</div></footer></body></html>`;
}
const notFound = { title: T('Page not found', 'الصفحة غير موجودة'), desc: T('Page not found.', 'الصفحة غير موجودة.'),
  body: (l, L) => head(L('This page does not exist', 'هذه الصفحة غير موجودة'), L('The link may be old or mistyped.', 'ربما يكون الرابط قديماً أو مكتوباً بشكل غير صحيح.')) + band('cream', `<div class="acts">${btn(l === 'ar' ? '/ar/' : '/', L('Go to the home page', 'اذهب إلى الصفحة الرئيسية'))}${btn(READER, ui.open[l], 'ghost')}</div>`) };

for (const [k, s] of Object.entries(sites)) {
  const out = path.join(here, k, 'public');
  fs.rmSync(out, { recursive: true, force: true });
  const put = (f, c) => { const p = path.join(out, f); fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, c); };
  for (const l of ['en', 'ar']) {
    for (const slug of Object.keys(s.pages)) put(`${l === 'ar' ? 'ar/' : ''}${slug ? slug + '/' : ''}index.html`, page(k, slug, l));
    put(`${l === 'ar' ? 'ar/' : ''}404.html`, page(k, '404', l));
  }
  fs.cpSync(path.join(here, 'assets'), path.join(out, 'site'), { recursive: true });
  fs.copyFileSync(path.join(here, 'share', `${k}.png`), path.join(out, 'site', 'share.png'));
  put('site/site.css', css);
  put('site/contact.js', fs.readFileSync(path.join(here, 'contact-page.js')));
  put('robots.txt', `User-agent: *\nAllow: /\nSitemap: https://${s.host}/sitemap.xml\n`);
  put('sitemap.xml', `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${Object.keys(s.pages).flatMap(p => ['', 'ar/'].map(a => `<url><loc>https://${s.host}/${a}${p ? p + '/' : ''}</loc></url>`)).join('')}</urlset>\n`);
  if (s.moved) put('_redirects', Object.entries(s.moved).flatMap(([a, b]) => ['', '/ar'].map(p => `${p}/${a}/* ${p}/${b}/ 301\n${p}/${a} ${p}/${b}/ 301`)).join('\n') + '\n');
  put('_headers', `/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n  X-Frame-Options: DENY\n/site/*\n  Cache-Control: public, max-age=86400\n`);
}
console.log('built, reader =', READER);

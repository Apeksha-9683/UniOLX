import type { Listing } from '../types';

// Store seller preference in the existing persisted specs JSON; no schema migration.
export const PRICE_TYPE_KEY = 'Price negotiability';
export function priceType(listing: Pick<Listing, 'specs'>): 'Negotiable' | 'Fixed price' | 'Ask seller' {
  const value = listing.specs?.[PRICE_TYPE_KEY];
  return value === 'Negotiable' || value === 'Fixed price' ? value : 'Ask seller';
}

// Old seed placeholders are not photographs. Keep actual saved images first.
export function listingPhotoUrls(listing: Pick<Listing, 'images'>): string[] {
  return (listing.images || []).filter(url => typeof url === 'string' && url.trim() && !url.startsWith('data:image/svg+xml,'));
}

const rect = (x:number,y:number,w:number,h:number,fill:string,rx=7) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="${fill}"/>`;
const line = (d:string,stroke='#514e47',width=5) => `<path d="${d}" stroke="${stroke}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" fill="none"/>`;
const ellipse = (x:number,y:number,rx:number,ry:number,fill:string) => `<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="${fill}"/>`;
const dark='#454a4c', silver='#aeb7b9', tan='#bd9067', blue='#647e91', orange='#cf8a45';

// Locally rendered representative illustrations, never presented as seller photos.
export function listingIllustration(title: string, category = ''): string {
  const t = title.toLowerCase(); const c = category.toLowerCase();
  let art = '';
  if (/usb.c hub|adapter|dongle/.test(t)) {
    art = line('M 215 162 C 245 162 244 102 275 102',dark,7)+rect(274,94,22,16,silver,3)+rect(75,142,145,48,dark,12)+rect(82,146,130,26,silver,8)+[0,1,2,3].map(i=>rect(87+i*31,174,23,9,'#1c252b',2)).join('');
  } else if (/keyboard/.test(t)) {
    art=rect(49,119,222,86,dark,10)+Array.from({length:5},(_,r)=>Array.from({length:13},(_,i)=>rect(58+i*15.5,128+r*13,12,10,r===0?'#bb7a57':'#c6c9c6',2)).join('')).join('')+rect(122,181,77,10,'#e2ded4',2);
  } else if (/mouse/.test(t)) {
    art=rect(111,73,98,146,dark,48)+line('M160 75V140 M113 140H207','#9ba6ab',3)+rect(154,92,12,30,silver,5);
  } else if (/chair/.test(t) && !/table/.test(t)) {
    art=rect(111,63,97,82,tan,10)+rect(103,145,111,28,'#a77750',5)+line('M112 170V221 M203 170V221 M119 145V118 M200 145V118','#79563d',8);
  } else if (/table|desk/.test(t) && !/fan|lamp|light|printer/.test(t)) {
    art=rect(56,110,208,28,tan,5)+line('M70 138V219 M249 138V219 M82 138V198 M238 138V198','#77583f',9)+rect(61,116,197,5,'#dfb68d',2);
  } else if (/monitor/.test(t)) {
    art=rect(57,63,206,125,dark,9)+rect(65,71,190,106,blue,4)+line('M160 190V211',dark,12)+rect(116,210,88,8,dark,3)+line('M81 159L139 91 M117 168L177 97','#829aa9',4);
  } else if (/laptop|macbook|thinkpad|pavilion/.test(t) && !/stand/.test(t)) {
    art=rect(75,63,170,119,dark,9)+rect(83,71,154,102,blue,3)+`<path d="M75 182H245L271 207H49Z" fill="${silver}"/><path d="M100 187H220L231 197H89Z" fill="#555b60"/>`+rect(140,199,40,5,'#d9dddb',2);
  } else if (/stand/.test(t)) {
    art=line('M79 189L135 85H239L185 189Z M79 189H185 M135 85L185 189 M239 85L263 189H185',silver,12)+line('M119 116H220',dark,7);
  } else if (/calculator/.test(t)) {
    art=rect(108,57,104,162,dark,12)+rect(119,70,82,36,'#c8d6bd',4)+Array.from({length:6},(_,r)=>Array.from({length:4},(_,i)=>rect(120+i*21,115+r*15,16,11,r===0?orange:silver,2)).join('')).join('');
  } else if (/book|notes|mathematics|physics|paper|drawing/.test(t)||/textbook|books/.test(c)) {
    art=rect(84,74,141,144,'#bd9a71',7)+rect(99,68,137,140,'#e8ddc7',7)+rect(80,61,140,139,blue,7)+rect(80,61,14,139,'#4a6274',5)+rect(105,87,92,7,'#e7d7b8',2)+rect(105,101,70,5,'#e7d7b8',2)+line('M105 162H195 M105 173H181','#d8d9ce',3);
  } else if (/fridge|refrigerator/.test(t)) {
    art=rect(99,55,122,165,silver,12)+rect(106,63,108,48,'#dce1df',6)+rect(106,116,108,96,'#e7e8e1',6)+rect(195,76,6,24,dark,3)+rect(195,130,6,40,dark,3);
  } else if (/kettle/.test(t)) {
    art=`<path d="M113 97Q86 139 101 190Q160 215 211 189Q225 145 195 97Z" fill="${silver}"/>`+line('M203 114Q259 111 236 175L214 182',dark,12)+`<path d="M113 112L73 99L101 155Z" fill="#9da5a5"/>`+rect(110,88,90,13,dark,6)+rect(119,200,80,7,dark,3);
  } else if (/lamp|study light/.test(t)) {
    art=rect(95,208,126,10,dark,5)+line('M158 208V153L205 89',dark,10)+`<path d="M182 70L238 85L227 117L171 102Z" fill="${orange}"/>`+line('M192 117L174 145 M213 121L215 149','#e6b45c',3);
  } else if (/cooler/.test(t)) {
    art=rect(101,55,118,159,silver,12)+rect(112,70,96,113,'#edf0e9',7)+Array.from({length:10},(_,i)=>line(`M121 ${80+i*10}H199`,blue,3)).join('')+rect(120,193,80,8,'#8b9899',4)+ellipse(123,217,8,8,dark)+ellipse(197,217,8,8,dark);
  } else if (/fan/.test(t)) {
    art=ellipse(160,132,72,72,'#a7b6b9')+ellipse(160,132,63,63,'#e0e4dd')+[0,120,240].map(a=>`<path d="M160 132Q119 104 142 77Q179 75 164 131Z" fill="${blue}" transform="rotate(${a} 160 132)"/>`).join('')+ellipse(160,132,13,13,dark)+line('M160 204V220',dark,9)+rect(111,217,98,8,dark,4);
  } else if (/printer/.test(t)) {
    art=rect(83,109,154,85,dark,10)+rect(105,68,110,65,'#e7e8e0',3)+rect(93,117,134,20,silver,4)+rect(106,161,108,49,'#f9f6ea',3)+line('M120 176H200 M120 185H186',blue,3);
  } else if (/speaker/.test(t)) {
    art=rect(108,61,104,157,dark,19)+[110,171].map(y=>ellipse(160,y,34,34,'#747f82')+ellipse(160,y,26,26,'#30363b')+ellipse(160,y,10,10,'#89999d')).join('');
  } else if (/earphone|neckband|earbud/.test(t)) {
    art=line('M105 132C77 72 114 54 160 54S243 72 215 132L203 179 M105 132L117 179',dark,8)+line('M117 179L105 204 M203 179L215 204',blue,5)+rect(92,195,22,24,dark,8)+rect(206,195,22,24,dark,8);
  } else if (/headphone/.test(t)) {
    art=line('M93 156V126A67 67 0 0 1 227 126V156',dark,15)+rect(78,137,42,65,blue,14)+rect(200,137,42,65,blue,14)+rect(90,145,21,48,dark,8)+rect(209,145,21,48,dark,8);
  } else if (/guitar/.test(t)) {
    art=`<path d="M137 139Q97 113 86 153Q60 214 127 223Q186 221 166 173Q155 150 137 139Z" fill="${tan}"/>`+line('M139 158L218 61',dark,17)+rect(210,47,23,30,tan,4)+ellipse(128,175,16,16,dark)+line('M118 198L221 59','#e8d5af',2);
  } else if (/racket|badminton/.test(t)) {
    art=`<ellipse cx="189" cy="103" rx="43" ry="61" transform="rotate(35 189 103)" fill="#dfe4d9" stroke="${blue}" stroke-width="9"/>`+line('M165 151L112 220',dark,11)+line('M158 77L213 134 M147 96L197 151 M164 136L213 77 M152 120L197 65','#a8aaa1',2);
  } else if (/cycle|bicycle/.test(t)) {
    art=`<circle cx="87" cy="177" r="43" fill="none" stroke="${dark}" stroke-width="8"/><circle cx="233" cy="177" r="43" fill="none" stroke="${dark}" stroke-width="8"/>`+line('M87 177L130 113L168 177H87L150 128H215L168 177 M233 177L215 112L230 98 M119 109H145',orange,7);
  } else if (/coat|shirt|clothing/.test(t)) {
    art=`<path d="M123 68L83 90L57 145L95 161L111 127L109 220H211L209 127L225 161L263 145L237 90L197 68L160 94Z" fill="#e5e5db" stroke="#a6a7a0" stroke-width="3"/>`+line('M160 94V218 M123 68L144 112L160 94L176 112L197 68','#a4a69e',3)+rect(177,143,22,25,'#c8cdc8',3);
  } else if (/mattress/.test(t)) {
    art=`<path d="M54 144L186 93L268 138L138 196Z" fill="#e7e1d2"/><path d="M54 144V174L138 224V196Z" fill="#c2b7a4"/><path d="M138 196L268 138V168L138 224Z" fill="#a99e8d"/>`+line('M85 150L184 109 M111 165L211 123 M138 181L239 137','#c9bda7',3);
  } else if (/organizer|storage/.test(t)) {
    art=rect(73,76,174,139,'#b6a28b',8)+[0,1,2].map(r=>rect(84,85+r*43,152,35,'#e0d0b5',5)+rect(141,98+r*43,38,7,'#a18565',3)).join('');
  } else if (/arduino|kit|circuit/.test(t)) {
    art=rect(70,83,180,128,'#4e817d',12)+rect(126,130,66,31,dark,4)+rect(73,103,37,35,silver,3)+[0,1,2,3,4,5,6,7].map(i=>rect(122+i*14,92,8,13,dark,2)+rect(122+i*14,190,8,13,dark,2)).join('');
  } else {
    art=`<path d="M65 111L160 70L255 111V195L160 232L65 195Z" fill="#d8b999"/><path d="M65 111L160 151L255 111M160 151V232" fill="none" stroke="#a78662" stroke-width="4"/>`+line('M112 91L207 131V163','#f7e4c6',10);
  }
  const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480" viewBox="0 0 320 240"><defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#fff9ef"/><stop offset="1" stop-color="#e9d9c0"/></linearGradient></defs><rect width="320" height="240" fill="url(#bg)"/><circle cx="160" cy="120" r="96" fill="#fffaf1"/><g transform="translate(18 4) scale(.89)">${ellipse(160,219,104,10,'#d5c8b3')}${art}</g><rect x="87" y="220" width="146" height="16" rx="8" fill="#fff9ef"/><text x="160" y="231" text-anchor="middle" font-family="Arial,sans-serif" font-size="8.5" fill="#695a48">ILLUSTRATION · NO PHOTO</text></svg>`;
  return 'data:image/svg+xml,'+encodeURIComponent(svg);
}

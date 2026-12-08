import { useRef, useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { motion, useScroll, useTransform } from 'motion/react';
import { ArrowRight, Bike, MapPin, ShoppingBag, MessageSquare, Sparkles, Star } from 'lucide-react';
import { getListings } from '../api';
import { Listing } from '../types';
import { Reveal } from '../components/Reveal';
import { Carousel, Slide } from '../components/Carousel';
import { Doodle } from '../components/Doodle';
import { ListingImage } from '../components/ui/ListingImage';
import { PriceTypeBadge } from '../components/ui/PriceTypeBadge';
import { listingPhotoUrls } from '../utils/listingPresentation';
const hasPhoto=(l:Listing)=>listingPhotoUrls(l).length>0;
const discountOf=(l:Listing)=>l.originalPrice>l.price?Math.round(100*(1-l.price/l.originalPrice)):0;
const inr=(n:number)=>'₹'+n.toLocaleString('en-IN');

const slides: Slide[] = [
  { image: `${import.meta.env.BASE_URL}design/thinkpad.jpg`, eyebrow: 'Laptops', title: 'Engineering laptops, lightly used', text: 'Check each listing for battery and charger details.' },
  { image: `${import.meta.env.BASE_URL}design/arduino.jpg`, eyebrow: 'Projects', title: 'Starter kits for lab sessions', text: 'Sensors, boards and wires from last semester, ready for the next one.' },
  { image: `${import.meta.env.BASE_URL}design/labcoat.jpg`, eyebrow: 'Lab gear', title: 'Coats and goggles before the practical', text: 'Pick them up at the library lawns or the hostel gate.' }
];

export function HomePage() {
  const [listings,setListings]=useState<Listing[]>([]);
  const [listingState, setListingState] = useState<'loading' | 'ready' | 'error'>('loading');
  useEffect(() => {
    let current = true;
    getListings().then(items => { if (current) { setListings(items); setListingState('ready'); } })
      .catch(() => { if (current) setListingState('error'); });
    return () => { current = false; };
  }, []);
  const heroRef = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({ target: heroRef, offset: ['start start', 'end start'] });
  const circleY = useTransform(scrollYProgress, [0, 1], [0, 90]);

  const available = listings.filter((l) => l.status === 'Available');
  // Feature items that have local photos first, so the tiles always show a picture.
  const featured = [...available]
    .sort((a, b) => Number(hasPhoto(b)) - Number(hasPhoto(a)) || discountOf(b) - discountOf(a))
    .slice(0, 4);
  const hero = available.find((l) => l.id === 'list_008' && hasPhoto(l)) ?? available.find(hasPhoto) ?? available[0];

  return (
    <div className="overflow-hidden">
      {/* HERO: layout follows the approved landing design */}
      <section ref={heroRef} className="relative mx-auto max-w-7xl px-5 pb-24 pt-10 md:px-8">
        <p className="text-center text-xs font-semibold uppercase tracking-[0.5em] text-orange">Pass it on, pay less</p>

        <div className="mt-10 grid items-center gap-12 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <motion.h1 initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8 }} className="font-display text-5xl leading-[1.08] md:text-6xl">
              Gear from seniors, fresh for you.
            </motion.h1>
            <p className="mt-6 max-w-sm text-muted leading-relaxed">Textbooks, laptops, cycles and hostel gear from verified college students.</p>
            <div className="mt-9 flex flex-wrap items-center gap-6">
              <Link to="/categories" className="rounded-full bg-forest px-8 py-3.5 text-sm font-semibold uppercase tracking-[0.15em] text-white transition-colors hover:bg-forest-deep">
                Explore now
              </Link>
              <Link to="/categories" className="inline-flex items-center gap-3 text-sm font-semibold uppercase tracking-[0.2em] text-orange">
                Browse <span className="h-px w-12 bg-orange" /> <ArrowRight size={14} />
              </Link>
            </div>
            <Link to="/search" className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-muted hover:text-orange"><Sparkles size={16}/> Ask Campus Buddy AI</Link>
          </div>

          <div className="relative lg:col-span-5">
            <Doodle variant="ring" className="-left-6 -top-6 h-40 w-40" />
            <motion.div style={{ y: circleY }} className="relative mx-auto aspect-square w-[min(440px,88vw)]">
              <div className="absolute inset-0 rounded-full bg-paper p-3.5 shadow-[0_30px_60px_-30px_rgba(34,32,28,0.45)]">
                <div className="h-full w-full overflow-hidden rounded-full">
                  <motion.div initial={{ scale: 1.15 }} animate={{ scale: 1 }} transition={{ duration: 1.8, ease: [0.22, 1, 0.36, 1] }} className="h-full w-full">
                    {hero ? <ListingImage listing={hero} className="h-full w-full object-cover" /> : <img src={`${import.meta.env.BASE_URL}design/macbook.jpg`} alt="Campus laptop" className="h-full w-full object-cover" />}
                  </motion.div>
                </div>
              </div>
              <div className="absolute -inset-5">
                <svg viewBox="0 0 200 200" className="h-full w-full animate-spin-slow">
                  <defs>
                    <path id="badgeRing" d="M100,100 m-94,0 a94,94 0 1,1 188,0 a94,94 0 1,1 -188,0" />
                  </defs>
                  <text className="fill-forest text-[10px] font-semibold uppercase tracking-[0.22em]">
                    <textPath href="#badgeRing">Verified students · Campus only · Verified students · Campus only ·</textPath>
                  </text>
                </svg>
              </div>
            </motion.div>
          </div>

          <div className="min-w-0 lg:col-span-3 lg:translate-x-4 xl:translate-x-8">
            <CampusPulse listings={available} state={listingState} />
          </div>
        </div>
      </section>

      {/* FEATURED: four circular product tiles, as in the landing design */}
      <section className="mx-auto max-w-7xl px-5 pb-28 md:px-8">
        <div className="grid grid-cols-2 gap-10 md:grid-cols-4">
          {featured.map((l, i) => (
            <Reveal key={l.id} delay={i * 0.08} className="text-center">
              <Link to={`/listing/${l.id}`} className="group block">
                <div className="mx-auto aspect-square w-[min(210px,100%)] rounded-full bg-paper p-2.5 shadow-[0_20px_40px_-26px_rgba(34,32,28,0.4)] transition-transform duration-500 group-hover:-translate-y-2">
                  <div className="h-full w-full overflow-hidden rounded-full bg-cream">
                    <ListingImage listing={l} className="h-full w-full object-cover transition-transform duration-[900ms] group-hover:scale-110" />
                  </div>
                </div>
                <p className="mx-auto mt-6 max-w-[220px] font-display text-lg leading-snug line-clamp-2">{l.title}</p>
                <p className="mt-2 flex items-center justify-center gap-2 text-sm">
                  <span className="font-bold text-forest">{inr(l.price)}</span>
                  {discountOf(l) > 0 && <span className="rounded bg-mintchip px-1.5 py-0.5 text-[11px] font-semibold text-forest">{discountOf(l)}% OFF</span>}
                </p>
                <div className="mt-2 flex justify-center"><PriceTypeBadge listing={l}/></div>
              </Link>
            </Reveal>
          ))}
        </div>
      </section>

      {/* HOW IT WORKS: green wave band with white cards, as in the landing design */}
      <section className="relative bg-forest-deep pb-24 pt-44 text-cream">
        <svg aria-hidden viewBox="0 0 1440 140" preserveAspectRatio="none" className="absolute inset-x-0 -top-px h-32 w-full text-forest-deep">
          <path d="M0,140 C360,0 1080,0 1440,140 L1440,140 L0,140 Z" fill="currentColor" />
        </svg>
        <div className="relative mx-auto max-w-7xl px-5 md:px-8">
          <Reveal>
            <h2 className="text-center font-display text-4xl md:text-5xl">How a trade works</h2>
          </Reveal>
          <div className="mt-14 grid gap-5 md:grid-cols-3">
            {[
              { n: '1', t: 'Find it', d: 'Search or browse. Browse listings from verified college students.', Icon: ShoppingBag },
              { n: '2', t: 'Chat with the seller', d: 'Discuss the item and agree on a price and pickup. Payment is arranged directly between you.', Icon: MessageSquare },
              { n: '3', t: 'Pick it up', d: 'Meet at the agreed campus pickup spot and confirm the trade with the existing PIN flow.', Icon: MapPin }
            ].map((s, i) => (
              <Reveal key={s.n} delay={i * 0.1}>
                <div className="h-full rounded-3xl bg-paper p-8 text-ink">
                  <div className="flex items-center justify-between">
                    <span className="grid h-11 w-11 place-items-center rounded-full bg-mintchip font-display text-lg font-semibold text-forest">{s.n}</span>
                    <s.Icon size={20} className="text-forest" />
                  </div>
                  <h3 className="mt-8 font-display text-2xl">{s.t}</h3>
                  <p className="mt-3 leading-relaxed text-muted">{s.d}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* RELATED IMAGES AND TEXT, rotating */}
      <section className="mx-auto max-w-7xl px-5 py-28 md:px-8">
        <div className="grid items-center gap-14 lg:grid-cols-[1fr_1.3fr]">
          <Reveal>
            <p className="text-xs font-semibold uppercase tracking-[0.3em] text-orange">Around campus</p>
            <h2 className="mt-4 font-display text-4xl md:text-5xl">Explore student essentials</h2>
            <p className="mt-5 max-w-md leading-relaxed text-muted">Explore categories and find useful gear for the semester.</p>
            <Link to="/categories" className="mt-8 inline-flex items-center gap-2 text-sm font-semibold text-forest hover:underline">
              Browse all listings <ArrowRight size={15} />
            </Link>
          </Reveal>
          <Reveal delay={0.1}>
            <Carousel slides={slides} />
          </Reveal>
        </div>
      </section>

      <StudentReviews />

      {/* SELL CALL TO ACTION */}
      <section className="mx-auto max-w-7xl px-5 pb-28 md:px-8">
        <Reveal>
          <div className="relative grid items-center gap-10 overflow-hidden rounded-3xl bg-tan/70 p-10 md:grid-cols-2 md:p-14">
            <Doodle variant="sun" className="right-12 top-8 h-20 w-20 text-orange/40" />
            <div className="relative">
              <h2 className="font-display text-4xl md:text-5xl">Have something gathering dust?</h2>
              <p className="mt-4 max-w-md leading-relaxed text-muted">List it in a few minutes. Give useful gear a second life.</p>
              <Link to="/sell" className="mt-8 inline-flex items-center gap-2 rounded-full bg-forest px-7 py-3.5 font-semibold text-white transition-colors hover:bg-forest-deep">
                List an item <ArrowRight size={16} />
              </Link>
            </div>
            <div className="relative flex justify-center">
              <Bike size={64} className="absolute -top-6 left-6 text-forest/30" aria-hidden />
              <div className="h-64 w-full max-w-sm overflow-hidden rounded-3xl">
                <img src={`${import.meta.env.BASE_URL}design/labcoat.jpg`} alt="" className="h-full w-full object-cover" />
              </div>
            </div>
          </div>
        </Reveal>
      </section>
    </div>
  );
}


// Small, editorial-style informational banner; one tile at a time.
function CampusPulse({ listings, state }: { listings: Listing[]; state: 'loading' | 'ready' | 'error' }) {
  const [active, setActive] = useState(0);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);
  useEffect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    const sync = () => setReducedMotion(media.matches);
    sync(); media.addEventListener('change', sync);
    return () => media.removeEventListener('change', sync);
  }, []);
  const counts = new Map<string, number>();
  listings.forEach(l => counts.set(l.category, (counts.get(l.category) ?? 0) + 1));
  const budget = listings.filter(l => Number.isFinite(l.price) && l.price < 500 && l.price >= 0).sort((a,b) => a.price-b.price);
  const latest = [...listings].filter(l => Number.isFinite(Date.parse(l.postedAt))).sort((a,b) => Date.parse(b.postedAt)-Date.parse(a.postedAt))[0];
  const banners: { id: string; title: string; detail: string; to: string; paper: string; tint: string; art: string }[] = [];
  if (budget.length) banners.push({ id: 'budget', title: 'Budget Finds', detail: `${budget.length} items under ₹500`, to: `/listing/${budget[0].id}`, paper: '#fffaf3', tint: '#f3dfb6', art: 'coins' });
  if (latest) banners.push({ id: 'new', title: 'New Arrivals', detail: 'Fresh listings on campus', to: `/listing/${latest.id}`, paper: '#fff9f5', tint: '#efd8c5', art: 'box' });
  const arts: Record<string, string> = {'Textbooks':'books','Electronics':'laptop','Cycles & Commute':'cycle','Hostel Essentials':'pillow','Lab & Drafting':'flask','Audio & Gadgets':'headphones','Fashion & Sports':'bag'};
  [...counts.entries()].sort((a,b)=>b[1]-a[1]).forEach(([category,count]) => banners.push({id:category,title:category,detail:`${count} available ${count===1?'item':'items'}`,to:`/categories?category=${encodeURIComponent(category)}`,paper:'#fafbf7',tint:category==='Textbooks'?'#dce7ef':'#dfe6d2',art:arts[category] ?? 'bag'}));
  if (state === 'ready') banners.push({ id:'reuse', title:'Go Green', detail:'Give preloved items a second life', to:'/sell', paper:'#fafbf4', tint:'#dce7c7', art:'leaf' });
  if (!banners.length) banners.push({ id:'empty', title:'Campus Finds', detail:state==='loading'?'Checking available items…':'Explore the marketplace', to:'/categories', paper:'#fffaf3', tint:'#ecdcc5', art:'bag' });
  const total = banners.length;
  const banner = banners[active % total];
  useEffect(() => {
    if (total < 2 || reducedMotion || hovered || focused) return;
    const timer = window.setInterval(() => setActive(i => (i+1) % total), 5500);
    return () => window.clearInterval(timer);
  }, [total, reducedMotion, hovered, focused]);
  return <Link to={banner.to} className="group mx-auto block w-full max-w-[230px] rounded-[15px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-orange lg:ml-auto lg:mr-0" onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)}>
    <div className="relative isolate overflow-hidden rounded-[15px] border border-[#e8e3d9] shadow-[0_2px_5px_rgba(54,42,26,.12),inset_0_0_0_2px_rgba(255,255,255,.65)]" style={{ backgroundColor: banner.paper }}>
      <motion.div key={banner.id} initial={reducedMotion ? false : {opacity:0}} animate={{opacity:1}} transition={{duration:reducedMotion?0:.35}} className="relative flex h-[108px] w-full items-center px-4 py-3">
        <svg viewBox="0 0 110 108" preserveAspectRatio="none" aria-hidden="true" className="absolute inset-y-0 right-0 h-full w-[44%]"><path d="M83 0 H110 V108 H0 Q27 86 49 80 Q72 72 68 45 Q64 17 83 0Z" fill={banner.tint}/></svg>
        <div className="relative z-10 w-[66%] pr-1">
          <h3 className="font-display text-[18px] font-bold leading-[1.08] tracking-[-.025em] text-[#211f1a]">{banner.title}</h3>
          <p className="mt-2 text-[11px] leading-[1.3] text-[#413d36]">{banner.detail}</p>
        </div>
        <div className="relative z-10 flex w-[34%] justify-center" aria-hidden="true"><BannerArt kind={banner.art}/></div>
      </motion.div>
    </div>
  </Link>;
}


// Small hand-drawn, filled illustrations, rather than interface icons.
function BannerArt({kind}:{kind:string}) {
  return <svg viewBox="0 0 96 96" className="h-[76px] w-[76px] shrink-0" fill="none" stroke="#34362e" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    {kind==='coins' ? <><path d="M49 24v37c0 13 35 13 35 0V24" fill="#d9a747"/><ellipse cx="66.5" cy="24" rx="17.5" ry="8" fill="#ffe09a"/><path d="M49 37c0 11 35 11 35 0M49 49c0 11 35 11 35 0"/><path d="M12 49v22c0 13 36 13 36 0V49" fill="#d9a747"/><ellipse cx="30" cy="49" rx="18" ry="8" fill="#ffe09a"/><path d="M12 60c0 11 36 11 36 0"/></> :
    kind==='box' ? <><path d="m18 40 30-13 32 13v35L48 86 18 73Z" fill="#caa36d"/><path d="m48 53 32-13v35L48 86Z" fill="#b58b56"/><path d="m18 40 30 13-13 15L5 52Zm30 13 32-13 11 14-31 14Z" fill="#efd0a0"/><path d="m18 40-8-15 31-10 7 12 32 13 8-15-32-10-8 12" fill="#e5bc82"/><path d="M48 53v33M48 7v7M23 6l5 8M72 7l-5 8" stroke="#a97b35"/></> :
    kind==='books' ? <><path d="m12 57 51-12 21 12v19L32 88 12 75Z" fill="#7794a7"/><path d="m17 61 15 9 47-11v13L32 83 17 74Z" fill="#fff3d8"/><path d="m13 36 48-12 22 12v18L32 67 13 55Z" fill="#9db4c2"/><path d="m18 40 14 9 46-11v12L32 62 18 54Z" fill="#fff3d8"/><path d="m20 18 45-10 16 10-45 13Z" fill="#c8d6df"/><path d="m20 18 16 13 45-13v15L36 45 20 32Z" fill="#7391a4"/><path d="m25 23 11 9 40-11v9L36 40 25 31Z" fill="#fff3d8"/></> :
    kind==='leaf' ? <><path d="M77 12C37 11 13 32 24 60c22 28 61 1 53-48Z" fill="#a5bf70"/><path d="M15 85c13-28 33-46 49-59M39 53l-2-19M44 47l19 3" stroke="#46633c" strokeWidth="3"/></> :
    kind==='laptop' ? <><path d="m24 17 60-3-9 51-60 3Z" fill="#515951"/><path d="m29 22 49-3-7 40-49 3Z" fill="#aebcc3"/><path d="m15 68 60-3 15 13-63 7-21-9Z" fill="#d0d2ca"/><path d="m37 73 22-2 5 4-23 3Z" fill="#9ca6a1"/></> :
    kind==='pillow' ? <><path d="M14 25Q47 34 82 23L78 39Q86 52 79 67L84 80Q48 71 12 80L17 63Q10 50 17 39Z" fill="#e3e8d7"/><path d="M22 37Q47 42 74 34M22 66Q48 61 73 69" stroke="#8c9b80"/></> :
    kind==='flask' ? <><path d="M35 12h26v10h-7v24l24 34q3 7-6 7H24q-9 0-6-7l24-34V22h-7Z" fill="#e8eff2"/><path d="m31 61 35 0 11 19q2 4-5 4H24q-6 0-4-4Z" fill="#a5b9d7"/><path d="M43 68h3M55 75h3"/></> :
    kind==='cycle' ? <><circle cx="23" cy="68" r="18" fill="#e2e5dc"/><circle cx="75" cy="68" r="18" fill="#e2e5dc"/><path d="m23 68 15-34 16 34H23l35-29 17 29-12-48h12M31 34h15" strokeWidth="3"/></> :
    kind==='headphones' ? <><path d="M18 53V43a30 30 0 0 1 60 0v10" strokeWidth="8" stroke="#798b9b"/><rect x="13" y="47" width="19" height="32" rx="8" fill="#b6c6d5"/><rect x="64" y="47" width="19" height="32" rx="8" fill="#b6c6d5"/></> :
    <><path d="M36 25V18q0-12 12-12t12 12v7" strokeWidth="4"/><rect x="18" y="20" width="60" height="67" rx="19" fill="#a9becb"/><path d="M63 23q15 17 12 55" stroke="#728b9b" strokeWidth="5"/><rect x="27" y="53" width="39" height="25" rx="8" fill="#d5e0e5"/><path d="M33 59h26"/></>}
  </svg>;
}


const reviews = [
  { name: 'Ananya R.', campus: 'BMSCE, 3rd year', text: 'Sold my old engineering drawing kit in one evening. Meeting the buyer on campus made pickup easy.', rating: 5 },
  { name: 'Karthik S.', campus: 'RVCE, 1st year', text: 'Got a second-hand cycle for less than half the shop price. Knowing the seller was a senior from my college made it feel safer.', rating: 5 },
  { name: 'Meghana P.', campus: 'PES, 2nd year', text: 'I cleared my hostel room before going home and made enough for next semester’s books.', rating: 4 },
  { name: 'Rohit D.', campus: 'MSRIT, 4th year', text: 'Every listing says exactly where on campus to meet. I could chat with the seller and arrange pickup easily.', rating: 5 },
  { name: 'Sneha K.', campus: 'UVCE, 2nd year', text: 'Found a lab coat and a scientific calculator before the practicals. Arranged the exchange directly with the seller.', rating: 5 },
];

function StudentReviews() {
  const [active, setActive] = useState(3);
  const [paused, setPaused] = useState(false);
  const [focused, setFocused] = useState(false);
  useEffect(() => {
    if (paused || focused || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const timer = window.setInterval(() => setActive(i => (i + 1) % reviews.length), 5500);
    return () => window.clearInterval(timer);
  }, [paused, focused]);
  return <section id="reviews" aria-label="Sample student reviews" className="overflow-hidden bg-[#F5E8D3] px-5 py-20 text-center md:py-24" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)} onFocusCapture={() => setFocused(true)} onBlurCapture={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setFocused(false); }}>
    <h2 className="font-display text-4xl md:text-5xl">What students say</h2>
    <div className="relative mx-auto mt-12 h-[300px] max-w-6xl sm:h-[330px]">
      {reviews.map((review,i) => {
        const offset = (i - active + reviews.length + 2) % reviews.length - 2;
        return <button type="button" key={review.name} onClick={() => setActive(i)} aria-label={`Show sample review by ${review.name}`} aria-hidden={offset !== 0 ? true : undefined} tabIndex={offset === 0 ? 0 : -1} className={`absolute left-1/2 top-1/2 flex h-[268px] w-[min(86vw,340px)] flex-col rounded-3xl border bg-paper p-6 text-left shadow-xl transition-all duration-500 motion-reduce:transition-none sm:h-[282px] sm:p-7 ${offset === 0 ? 'border-[#B96B37] opacity-100' : 'pointer-events-none hidden border-line md:flex md:pointer-events-auto'}`} style={{ transform: `translate(calc(-50% + ${offset * 185}px), calc(-50% + ${Math.abs(offset) * 12}px)) rotate(${offset * 7}deg) scale(${1 - Math.abs(offset) * 0.06})`, zIndex: 10 - Math.abs(offset), opacity: offset === 0 ? 1 : Math.abs(offset) === 1 ? 0.95 : 0.55 }}>
          <div className="flex gap-1 text-[#DCA319]" aria-label={`${review.rating} out of 5 stars`}>{Array.from({length:5},(_,k) => <Star key={k} size={17} fill={k < review.rating ? 'currentColor' : 'none'} className={k < review.rating ? '' : 'text-line'}/>)}</div>
          <blockquote className="mt-4 flex-1 font-display text-lg leading-relaxed">“{review.text}”</blockquote>
          <div className="mt-4 flex items-center gap-3 border-t border-line pt-4"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-forest-deep font-semibold text-cream">{review.name[0]}</span><span className="text-sm"><span className="block font-semibold">{review.name}</span><span className="text-xs text-muted">{review.campus}</span></span></div>
        </button>;
      })}
    </div>
    <div className="mt-3 flex justify-center gap-2">{reviews.map((r,i) => <button type="button" key={r.name} aria-label={`Review ${i+1}`} aria-pressed={i===active} onClick={() => setActive(i)} className={`h-3 rounded-full transition-all ${i===active ? 'w-8 bg-orange' : 'w-3 bg-[#C9B9A0]'}`} />)}</div>
    <p className="mt-6 text-xs text-muted">Sample reviews for the prototype.</p>
  </section>;
}

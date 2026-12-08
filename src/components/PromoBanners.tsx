import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowRight, ChevronLeft, ChevronRight } from 'lucide-react';
import { ListingCategory } from '../types';

export interface Banner {
  image: string;
  kicker: string;
  line: string; // first part of the headline
  accent: string; // last word(s), shown in colour
  sub: string;
  cta: string;
  category?: ListingCategory;
  to?: string;
  tint: string; // colour of the fade laid over the photo
}

const HEAD = "'Fraunces', Georgia, serif";

// Ad-style banners for UniOLX itself (no fake sales): a faded photo with a pun on top.
export const BANNERS: Banner[] = [
  { image: `${import.meta.env.BASE_URL}design/thinkpad.jpg`, kicker: 'Electronics', line: 'Charge up your', accent: 'semester.', sub: 'Laptops, calculators and gadgets from seniors, lightly used and easy on the wallet.', cta: 'Explore electronics', category: 'Electronics', tint: '70,35,14' },
  { image: `${import.meta.env.BASE_URL}design/textbook.jpg`, kicker: 'Textbooks', line: 'Turn the page on', accent: 'high prices.', sub: 'The same syllabus, a fraction of the cost. Pick up what your seniors finished with.', cta: 'Shop textbooks', category: 'Textbooks', tint: '95,48,16' },
  { image: `${import.meta.env.BASE_URL}design/bicycle.jpg`, kicker: 'Cycles & Commute', line: 'Pedal past the', accent: 'price tag.', sub: 'Cycles for the long walk between the hostel and the lab block.', cta: 'See cycles', category: 'Cycles & Commute', tint: '31,26,23' },
  { image: `${import.meta.env.BASE_URL}design/headphones.jpg`, kicker: 'Audio & Gadgets', line: 'Turn up the music,', accent: 'not the price.', sub: 'Headphones and gadgets that already survived one exam season.', cta: 'Shop audio', category: 'Audio & Gadgets', tint: '70,35,14' },
  { image: `${import.meta.env.BASE_URL}design/mattress.jpg`, kicker: 'Hostel Essentials', line: 'Make your hostel room feel', accent: 'like home.', sub: 'Mattresses, lamps and shelves, handed down floor by floor.', cta: 'Hostel picks', category: 'Hostel Essentials', tint: '95,48,16' },
  { image: `${import.meta.env.BASE_URL}design/labcoat.jpg`, kicker: 'Lab & Drafting', line: 'Suit up. The practical', accent: 'starts at 9.', sub: 'Lab coats, drafters and kits, ready before the bell.', cta: 'Get lab gear', category: 'Lab & Drafting', tint: '31,26,23' },
  { image: `${import.meta.env.BASE_URL}design/campus-building.jpg`, kicker: 'Sell on UniOLX', line: 'Got stuff gathering dust?', accent: 'Pass it on.', sub: 'List it in a few minutes. A junior on your campus is already looking for it.', cta: 'List an item', to: '/sell', tint: '70,35,14' }
];

export function PromoBanners({ onPick }: { onPick: (c: ListingCategory) => void }) {
  const [i, setI] = useState(0);
  const [paused, setPaused] = useState(false);
  const n = BANNERS.length;

  useEffect(() => {
    if (paused) return;
    const t = setInterval(() => setI((k) => (k + 1) % n), 5000);
    return () => clearInterval(t);
  }, [paused, n]);

  const b = BANNERS[i];
  const cta = 'mt-5 inline-flex items-center gap-2 rounded-full bg-cream px-6 py-2.5 text-sm font-semibold text-forest-deep transition-colors hover:bg-white';

  return (
    <section className="mx-auto max-w-7xl px-5 pt-6 md:px-8" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
      <div className="relative h-[250px] overflow-hidden rounded-3xl bg-forest-deep text-white md:h-[330px]">
        <AnimatePresence>
          <motion.div key={i} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.9 }} className="absolute inset-0">
            <img src={b.image} alt="" className="h-full w-full object-cover opacity-45" />
            <div className="absolute inset-0" style={{ background: `linear-gradient(100deg, rgba(${b.tint},0.95) 0%, rgba(${b.tint},0.75) 45%, rgba(${b.tint},0.25) 100%)` }} />
            <div className="absolute inset-0 flex flex-col justify-center px-7 md:px-14">
              <p className="text-xs font-semibold uppercase tracking-[0.3em] text-tan">{b.kicker}</p>
              <h2 className="mt-3 max-w-2xl text-4xl font-bold leading-[1.05] md:text-6xl" style={{ fontFamily: HEAD, textShadow: '0 2px 18px rgba(0,0,0,0.35)' }}>
                {b.line} <em className="font-semibold italic" style={{ color: '#F2B987' }}>{b.accent}</em>
              </h2>
              <p className="mt-3 hidden max-w-lg text-sm text-white/85 sm:block md:text-base">{b.sub}</p>
              <div>
                {b.to ? (
                  <Link to={b.to} className={cta}>{b.cta} <ArrowRight size={15} /></Link>
                ) : (
                  <button type="button" onClick={() => b.category && onPick(b.category)} className={cta}>{b.cta} <ArrowRight size={15} /></button>
                )}
              </div>
            </div>
          </motion.div>
        </AnimatePresence>

        <button type="button" aria-label="Previous banner" onClick={() => setI((i - 1 + n) % n)} className="absolute left-3 top-1/2 z-10 hidden h-9 w-9 -translate-y-1/2 place-items-center rounded-full bg-black/30 hover:bg-black/50 md:grid"><ChevronLeft size={18} /></button>
        <button type="button" aria-label="Next banner" onClick={() => setI((i + 1) % n)} className="absolute right-3 top-1/2 z-10 hidden h-9 w-9 -translate-y-1/2 place-items-center rounded-full bg-black/30 hover:bg-black/50 md:grid"><ChevronRight size={18} /></button>
        <div className="absolute bottom-4 right-6 z-10 flex gap-1.5">
          {BANNERS.map((_, k) => (
            <button key={k} type="button" aria-label={`Banner ${k + 1}`} onClick={() => setI(k)} className={`h-1.5 rounded-full transition-all duration-500 ${k === i ? 'w-6 bg-tan' : 'w-1.5 bg-white/50'}`} />
          ))}
        </div>
      </div>
    </section>
  );
}

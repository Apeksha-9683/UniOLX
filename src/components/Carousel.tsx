import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';

export interface Slide {
  image: string;
  eyebrow: string;
  title: string;
  text: string;
}

// Rotating related images and text. The dots only indicate position, there are no action buttons.
export function Carousel({ slides, interval = 5500 }: { slides: Slide[]; interval?: number }) {
  const [i, setI] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setI((n) => (n + 1) % slides.length), interval);
    return () => clearInterval(t);
  }, [slides.length, interval]);

  const s = slides[i];
  return (
    <div className="relative h-[360px] overflow-hidden rounded-3xl bg-forest-deep text-cream">
      <AnimatePresence>
        <motion.img
          key={s.image}
          src={s.image}
          alt=""
          initial={{ opacity: 0 }}
          animate={{ opacity: 0.85 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 1 }}
          className="absolute inset-0 h-full w-full object-cover"
        />
      </AnimatePresence>
      <div className="absolute inset-0 bg-gradient-to-t from-forest-deep via-forest-deep/50 to-forest-deep/10" />
      <AnimatePresence mode="wait">
        <motion.div key={s.title} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.45 }} className="absolute inset-x-0 bottom-0 p-8">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-tan">{s.eyebrow}</p>
          <p className="mt-2 font-display text-3xl">{s.title}</p>
          <p className="mt-2 max-w-md text-cream/80">{s.text}</p>
        </motion.div>
      </AnimatePresence>
      <div className="absolute right-6 top-6 flex gap-1.5">
        {slides.map((_, k) => (
          <span key={k} className={`h-1.5 rounded-full transition-all duration-500 ${k === i ? 'w-6 bg-tan' : 'w-1.5 bg-cream/50'}`} />
        ))}
      </div>
    </div>
  );
}

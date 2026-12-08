import React from 'react';
import { priceType } from '../../utils/listingPresentation';
import type { Listing } from '../../types';
export function PriceTypeBadge({listing}: {listing: Pick<Listing, 'specs'>}) {
  const value = priceType(listing);
  return <span className={`inline-flex w-fit rounded-full border px-2.5 py-1 text-[11px] font-medium whitespace-nowrap ${value === 'Negotiable' ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : value === 'Fixed price' ? 'border-[#e8cfae] bg-[#fff4df] text-[#92520d]' : 'border-line bg-cream text-muted'}`}>{value}</span>;
}

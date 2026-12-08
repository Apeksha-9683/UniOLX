import React, { useState } from 'react';
import { listingIllustration, listingPhotoUrls } from '../../utils/listingPresentation';
import type { Listing } from '../../types';

type Props = Omit<React.ImgHTMLAttributes<HTMLImageElement>, 'src'> & {
  listing: Pick<Listing, 'title' | 'images'> & { category?: string };
  imageIndex?: number;
};
export function ListingImage({ listing, imageIndex = 0, alt, ...props }: Props) {
  const urls = listingPhotoUrls(listing);
  const candidates = [...new Set([urls[imageIndex], ...urls].filter(Boolean))];
  const [failed, setFailed] = useState<string[]>([]);
  const photo = candidates.find(url => !failed.includes(url));
  const fallback = listingIllustration(listing.title, listing.category);
  return <img {...props} src={photo || fallback} alt={photo ? (alt ?? listing.title) : `${listing.title} — illustrative image, actual photo unavailable`} referrerPolicy="no-referrer" onError={event => { if (photo) setFailed(old => [...old, photo]); props.onError?.(event); }} />;
}

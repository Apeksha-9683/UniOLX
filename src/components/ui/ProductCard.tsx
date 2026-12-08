import React, {useState, useEffect} from 'react';
import {Link} from 'react-router-dom';
import {Heart,ShieldCheck} from 'lucide-react';
import {Listing} from '../../types';
import {toggleWishlist} from '../../api';
import {ListingImage} from './ListingImage';
import {PriceTypeBadge} from './PriceTypeBadge';
import {StatusBadge} from './StatusBadge';
import {useAuth} from '../../context/AuthContext';
export interface ProductCardProps { listing: Listing; onToggleWishlist?: (id:string,e:React.MouseEvent)=>void; }
export const ProductCard: React.FC<ProductCardProps> = ({listing,onToggleWishlist})=>{
 const [saved,setSaved]=useState(!!listing.isWishlisted); const [busy,setBusy]=useState(false);const {user}=useAuth();
 useEffect(()=>{setSaved(!!listing.isWishlisted)},[listing.id,listing.isWishlisted]);
 const off=listing.originalPrice>listing.price?Math.round(100*(1-listing.price/listing.originalPrice)):0;
 return <article className="group relative flex h-full flex-col overflow-hidden rounded-2xl border border-black/30 bg-paper shadow-[2px_2px_0_rgba(31,26,23,0.09)] transition-shadow hover:shadow-lg">
 <div className="relative aspect-[5/4] overflow-hidden bg-cream"><Link to={`/listing/${listing.id}`} className="block h-full"><ListingImage listing={listing} loading="lazy" className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"/></Link>
 <div className="absolute left-3 top-3"><StatusBadge status={listing.status} size="sm"/></div>
 {user?.id!==listing.seller.id&&<button disabled={busy} aria-label={saved?'Remove from wishlist':'Save to wishlist'} onClick={async(e)=>{if(onToggleWishlist){onToggleWishlist(listing.id,e);setSaved(!saved);return;}setBusy(true);try{setSaved(await toggleWishlist(listing.id))}catch{}finally{setBusy(false)}}} className="absolute right-3 top-3 grid h-9 w-9 place-items-center rounded-full bg-paper shadow-sm"><Heart size={17} fill={saved?'currentColor':'none'} className={saved?'text-[#E5383B]':''}/></button>}</div>
 <Link to={`/listing/${listing.id}`} className="flex flex-1 flex-col gap-2 p-4"><span className="w-fit rounded-md bg-tan px-2.5 py-1 text-xs font-medium">{listing.category}</span><h3 className="font-medium leading-snug line-clamp-2 min-h-[2.75rem]">{listing.title}</h3><div className="flex flex-wrap items-center gap-2"><span className="text-lg font-bold">₹{listing.price.toLocaleString('en-IN')}</span><PriceTypeBadge listing={listing}/>{off>0&&<><span className="text-sm text-muted line-through">₹{listing.originalPrice.toLocaleString('en-IN')}</span><span className="rounded-md bg-mintchip px-2 py-0.5 text-xs font-semibold">{off}% OFF</span></>}</div><div className="mt-auto flex items-center justify-between gap-2 pt-2 text-xs text-muted"><span>{listing.condition} · by {listing.seller.name.split(' ')[0]}</span>{listing.seller.isVerified&&<ShieldCheck size={15} className="text-[#10B981] shrink-0"/>}</div><p className="truncate text-xs text-muted">{listing.campusPickupSpot}</p></Link></article>
};

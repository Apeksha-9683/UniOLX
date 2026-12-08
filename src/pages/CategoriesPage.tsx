import { ListingImage } from '../components/ui/ListingImage';
import { PriceTypeBadge } from '../components/ui/PriceTypeBadge';
import { PromoBanners } from '../components/PromoBanners';
import { LayoutGrid, List } from 'lucide-react';
import React, { useState, useEffect, useMemo } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { getListings, getColleges } from '../api';
import { Listing, College } from '../types';
import { ProductCard } from '../components/ui/ProductCard';
import { Chip } from '../components/ui/Chip';
import { Button } from '../components/ui/Button';
import { Skeleton } from '../components/ui/Skeleton';
import { EmptyState } from '../components/ui/EmptyState';
import {
  Filter,
  Search,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  X,
  SlidersHorizontal,
  MapPin,
  Check,
  Tag
} from 'lucide-react';

export const CategoriesPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialCategory = searchParams.get('category') || 'All';
  const initialSearch = searchParams.get('q') || '';
  const initialSort = (searchParams.get('sort') as any) || 'newest';

  const [allListings, setAllListings] = useState<Listing[]>([]);
  const [colleges, setColleges] = useState<College[]>([]);
  const [loading, setLoading] = useState(true);

  // Filter states
  const [searchQuery, setSearchQuery] = useState(initialSearch);
  const [selectedCategory, setSelectedCategory] = useState(initialCategory);
  const [selectedCollege, setSelectedCollege] = useState('all');
  const [selectedCondition, setSelectedCondition] = useState('all');
  const [selectedStatus, setSelectedStatus] = useState<'all' | 'Available'>('all');
  const [minPrice, setMinPrice] = useState<number | ''>('');
  const [maxPrice, setMaxPrice] = useState<number | ''>('');
  const [sortBy, setSortBy] = useState<'newest' | 'price_low' | 'price_high' | 'discount'>(initialSort);

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);
  const itemsPerPage = 9;
  const [view,setView]=useState<'grid'|'list'>('grid');
  const [filtersOpen,setFiltersOpen]=useState(false);
  const [failed,setFailed]=useState(false);

  const categories = [
    'All',
    'Textbooks',
    'Electronics',
    'Cycles & Commute',
    'Hostel Essentials',
    'Lab & Drafting',
    'Audio & Gadgets',
    'Fashion & Sports'
  ];

  const conditions = [
    { label: 'All Conditions', value: 'all' },
    { label: 'Like New', value: 'Like New' },
    { label: 'Good', value: 'Good' },
    { label: 'Fair', value: 'Fair' }
  ];

  useEffect(() => {
    Promise.all([getListings(), getColleges()]).then(([items, cols]) => {
      setAllListings(items);
      setColleges(cols);
      setLoading(false);
    }).catch(()=>{setFailed(true);setLoading(false)});
  }, []);

  useEffect(()=>{setSelectedCategory(searchParams.get("category") || "All");setSearchQuery(searchParams.get("q") || "");},[searchParams]);
  // Filter & sort logic
  const filteredAndSortedListings = useMemo(() => {
    let result = [...allListings];

    // Category
    if (selectedCategory !== 'All') {
      result = result.filter((item) => item.category === selectedCategory);
    }

    // College
    if (selectedCollege !== 'all') {
      result = result.filter((item) => item.collegeId.toLowerCase() === selectedCollege.toLowerCase());
    }

    // Condition
    if (selectedCondition !== 'all') {
      result = result.filter((item) => item.condition === selectedCondition);
    }

    // Status
    if (selectedStatus === 'Available') {
      result = result.filter((item) => item.status === 'Available');
    }

    // Price range
    if (minPrice !== '') {
      result = result.filter((item) => item.price >= Number(minPrice));
    }
    if (maxPrice !== '') {
      result = result.filter((item) => item.price <= Number(maxPrice));
    }

    // Text search query
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      result = result.filter(
        (item) =>
          item.title.toLowerCase().includes(q) ||
          item.description.toLowerCase().includes(q) ||
          item.tags.some((t) => t.toLowerCase().includes(q)) ||
          item.campusPickupSpot.toLowerCase().includes(q)
      );
    }

    // Sort
    if (sortBy === 'price_low') {
      result.sort((a, b) => a.price - b.price);
    } else if (sortBy === 'price_high') {
      result.sort((a, b) => b.price - a.price);
    } else if (sortBy === 'discount') {
      result.sort((a, b) => {
        const discA = (a.originalPrice - a.price) / a.originalPrice;
        const discB = (b.originalPrice - b.price) / b.originalPrice;
        return discB - discA;
      });
    }

    return result;
  }, [allListings, selectedCategory, selectedCollege, selectedCondition, selectedStatus, minPrice, maxPrice, searchQuery, sortBy]);

  // Reset pagination on filter change
  useEffect(() => {
    setCurrentPage(1);
  }, [selectedCategory, selectedCollege, selectedCondition, selectedStatus, minPrice, maxPrice, searchQuery, sortBy]);

  // Pagination slices
  const totalPages = Math.ceil(filteredAndSortedListings.length / itemsPerPage) || 1;
  const paginatedListings = filteredAndSortedListings.slice(
    (currentPage - 1) * itemsPerPage,
    currentPage * itemsPerPage
  );

  const activeFiltersCount = [
    selectedCategory !== 'All',
    selectedCollege !== 'all',
    selectedCondition !== 'all',
    selectedStatus !== 'all',
    minPrice !== '',
    maxPrice !== '',
    searchQuery.trim() !== ''
  ].filter(Boolean).length;

  const handleResetFilters = () => {
    setSelectedCategory('All');
    setSelectedCollege('all');
    setSelectedCondition('all');
    setSelectedStatus('all');
    setMinPrice('');
    setMaxPrice('');
    setSearchQuery('');
    setSortBy('newest');
    setSearchParams({});
  };

  const field='w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm';
  const sidebar=<aside className="rounded-2xl border border-line bg-paper p-5 space-y-5"><div className="flex items-center justify-between"><h2 className="text-2xl font-display">Filters</h2><button onClick={handleResetFilters} className="text-xs font-semibold text-orange">Clear all</button></div>
    <div className="border-t border-line pt-4 space-y-3"><p className="font-semibold text-sm">Category</p>{categories.map(cat=><label key={cat} className="flex gap-2 items-center text-sm"><input type="radio" name="category" checked={selectedCategory===cat} onChange={()=>setSelectedCategory(cat)} className="accent-orange"/>{cat}</label>)}</div>
    <div className="border-t border-line pt-4 space-y-3"><p className="font-semibold text-sm">Condition</p>{[...conditions,{label:'Heavily Used',value:'Heavily Used'}].map(cond=><label key={cond.value} className="flex gap-2 items-center text-sm"><input type="radio" name="condition" checked={selectedCondition===cond.value} onChange={()=>setSelectedCondition(cond.value)} className="accent-orange"/>{cond.label}</label>)}</div>
    <div className="border-t border-line pt-4 space-y-3"><p className="font-semibold text-sm">Price range (₹)</p><div className="grid grid-cols-2 gap-2"><input aria-label="Minimum price" type="number" min="0" placeholder="Min" value={minPrice} onChange={e=>setMinPrice(e.target.value===''?'':Math.max(0,Number(e.target.value)))} className={field}/><input aria-label="Maximum price" type="number" min="0" placeholder="Max" value={maxPrice} onChange={e=>setMaxPrice(e.target.value===''?'':Math.max(0,Number(e.target.value)))} className={field}/></div></div>
    <div className="border-t border-line pt-4 space-y-3"><label className="font-semibold text-sm" htmlFor="campus-filter">Campus</label><select id="campus-filter" value={selectedCollege} onChange={e=>setSelectedCollege(e.target.value)} className={field}><option value="all">All colleges</option>{colleges.map(c=><option key={c.id} value={c.id}>{c.shortName}</option>)}</select><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={selectedStatus==='Available'} onChange={e=>setSelectedStatus(e.target.checked?'Available':'all')} className="accent-orange"/>Available only</label></div></aside>;
  return <div>
    <PromoBanners onPick={c=>{setSelectedCategory(c);document.getElementById('browse-results')?.scrollIntoView({behavior:'smooth'})}}/>
    <section className="relative mt-7 overflow-hidden bg-forest-deep text-cream"><img src={`${import.meta.env.BASE_URL}design/campus-building.jpg`} alt="" className="absolute inset-0 h-full w-full object-cover opacity-30"/><div className="absolute inset-0 bg-gradient-to-r from-forest-deep via-forest-deep/80 to-transparent"/><div className="relative mx-auto grid max-w-7xl gap-8 items-center px-5 py-12 md:px-8 lg:grid-cols-2"><div><h1 className="font-display text-4xl md:text-5xl tracking-wide">BROWSE CAMPUS FINDS</h1><p className="mt-3 text-xs uppercase tracking-[0.3em] text-tan">Buy. Sell. Exchange.</p></div><form onSubmit={e=>{e.preventDefault();document.getElementById('browse-results')?.scrollIntoView({behavior:'smooth'})}} className="flex items-center gap-2 rounded-full bg-paper p-2 pl-5 text-ink"><Search size={19} className="shrink-0 text-muted"/><input aria-label="Search listings" value={searchQuery} onChange={e=>setSearchQuery(e.target.value)} placeholder="Search textbooks, electronics, cycles..." className="min-w-0 flex-1 bg-transparent py-2"/><button className="rounded-full bg-orange px-5 py-2.5 text-white text-sm font-semibold">Search</button></form></div></section>
    <div className="mx-auto mt-8 max-w-7xl px-5 md:px-8" id="browse-results"><div className="no-scrollbar flex gap-2.5 overflow-x-auto pb-2">{categories.map(cat=><button key={cat} onClick={()=>setSelectedCategory(cat)} className={`shrink-0 rounded-full px-5 py-2.5 text-sm font-medium ${selectedCategory===cat?'bg-orange text-white':'bg-tan/60 hover:bg-tan'}`}>{cat==='All'?'All items':cat} <span className="ml-1 rounded-full bg-paper/25 px-2 py-0.5 text-xs">{cat==='All'?allListings.length:allListings.filter(l=>l.category===cat).length}</span></button>)}</div></div>
    <div className="mx-auto mt-8 grid max-w-7xl gap-8 px-5 pb-20 md:px-8 lg:grid-cols-[250px_1fr]"><div className="hidden lg:block h-fit sticky top-24">{sidebar}</div><div className="min-w-0"><div className="mb-6 flex flex-wrap items-center justify-between gap-3"><div className="flex items-center gap-3"><button onClick={()=>setFiltersOpen(true)} className="lg:hidden rounded-full border bg-paper px-4 py-2 text-sm">Filters ({activeFiltersCount})</button><p className="font-semibold">Listings <span className="text-muted font-normal">· {filteredAndSortedListings.length} items</span></p></div><div className="flex items-center gap-2"><select aria-label="Sort listings" value={sortBy} onChange={e=>setSortBy(e.target.value as typeof sortBy)} className="rounded-full border bg-paper px-4 py-2 text-sm"><option value="newest">Newest first</option><option value="price_low">Price: low to high</option><option value="price_high">Price: high to low</option><option value="discount">Biggest discount</option></select><div className="flex rounded-full border bg-paper p-1">{(['grid','list'] as const).map(v=><button key={v} aria-label={`${v} view`} onClick={()=>setView(v)} className={`grid h-8 w-8 place-items-center rounded-full ${view===v?'bg-orange text-white':'text-muted'}`}>{v==='grid'?<LayoutGrid size={15}/>:<List size={15}/>}</button>)}</div></div></div>
    {loading?<div className="grid grid-cols-2 xl:grid-cols-3 gap-5">{Array.from({length:6},(_,i)=><Skeleton key={i} variant="rectangular" className="h-64 rounded-2xl"/>)}</div>:failed?<p className="p-8 bg-paper rounded-2xl">Could not load listings. Please refresh and check the server connection.</p>:!paginatedListings.length?<div className="rounded-2xl bg-tan/50 p-12 text-center"><h2 className="text-2xl">Nothing matches that yet</h2><button onClick={handleResetFilters} className="mt-3 text-orange">Clear filters</button></div>:view==='grid'?<div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-5">{paginatedListings.map(item=><ProductCard key={item.id} listing={item}/>)}</div>:<div className="space-y-3">{paginatedListings.map(item=><button key={item.id} onClick={()=>navigate(`/listing/${item.id}`)} className="w-full flex items-center gap-4 rounded-2xl border bg-paper p-4 text-left"><ListingImage listing={item} alt="" className="h-20 w-24 object-cover rounded-xl"/><div className="min-w-0 flex-1"><span className="text-xs bg-tan px-2 py-1 rounded-md">{item.category}</span><p className="mt-2 font-medium truncate">{item.title}</p><p className="text-xs text-muted">{item.condition} · {item.status} · {item.seller.name}</p></div><div className="flex flex-col items-end gap-2"><span className="font-bold">₹{item.price.toLocaleString('en-IN')}</span><PriceTypeBadge listing={item}/></div></button>)}</div>}
    {totalPages>1&&<div className="mt-10 flex justify-center items-center gap-4"><button disabled={currentPage===1} onClick={()=>{setCurrentPage(p=>p-1);document.getElementById('browse-results')?.scrollIntoView()}} className="rounded-full border bg-paper p-3 disabled:opacity-40"><ChevronLeft size={18}/></button><span className="text-sm">{currentPage} / {totalPages}</span><button disabled={currentPage===totalPages} onClick={()=>{setCurrentPage(p=>p+1);document.getElementById('browse-results')?.scrollIntoView()}} className="rounded-full border bg-paper p-3 disabled:opacity-40"><ChevronRight size={18}/></button></div>}</div></div>
    {filtersOpen&&<div className="fixed inset-0 z-50 bg-black/40 p-4 lg:hidden" onClick={()=>setFiltersOpen(false)}><div className="max-h-full overflow-y-auto max-w-sm" onClick={e=>e.stopPropagation()}><button onClick={()=>setFiltersOpen(false)} className="w-full rounded-xl bg-orange text-white p-3 mb-2">Show results</button>{sidebar}</div></div>}
  </div>;
};

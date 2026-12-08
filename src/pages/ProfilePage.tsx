import { ListingImage } from '../components/ui/ListingImage';
import { PriceTypeBadge } from '../components/ui/PriceTypeBadge';
import { PRICE_TYPE_KEY, priceType } from '../utils/listingPresentation';
import React, { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  getCurrentUser,
  updateCurrentUser,
  getMyListings,
  getWishlist,
  getTrades,
  deactivateListing,
  archiveListing,
  updateListing,
  toggleWishlist
} from '../api';
import { User, Listing, Trade } from '../types';
import { ProductCard } from '../components/ui/ProductCard';
import { Button } from '../components/ui/Button';
import { Skeleton } from '../components/ui/Skeleton';
import { StatusBadge } from '../components/ui/StatusBadge';
import { Modal } from '../components/ui/Modal';
import { EmptyState } from '../components/ui/EmptyState';
import { useToast } from '../components/ui/Toast';
import {
  ShieldCheck,
  Star,
  GraduationCap,
  Mail,
  CheckCircle2,
  KeyRound,
  Edit,
  Power,
  Trash2,
  Heart,
  Package,
  Layers,
  MapPin,
  Clock,
  ExternalLink,
  PlusCircle, UserRound, Tag
} from 'lucide-react';

export const ProfilePage: React.FC = () => {
  const navigate = useNavigate();
  const { logout, refreshUser } = useAuth();
  const { showToast } = useToast();

  const [user, setUser] = useState<User | null>(null);
  const [myListings, setMyListings] = useState<Listing[]>([]);
  const [wishlistItems, setWishlistItems] = useState<Listing[]>([]);
  const [tradeHistory, setTradeHistory] = useState<Trade[]>([]);
  const [loading, setLoading] = useState(true);

  // Active tab: 'listings' | 'wishlist' | 'orders'
  const [activeTab, setActiveTab] = useState<'details' | 'listings' | 'wishlist' | 'orders'>('details');

  const [editingProfile, setEditingProfile] = useState(false);
  const [profileName, setProfileName] = useState('');
  const [profileBranch, setProfileBranch] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileSaved, setProfileSaved] = useState(false);
  const saveProfile = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!profileName.trim()) return;
    setSavingProfile(true);
    try {
      const updated = await updateCurrentUser({ name: profileName.trim(), branch: profileBranch.trim() });
      setUser(updated);
      setEditingProfile(false);
      setProfileSaved(true);
      showToast('Profile updated successfully', 'success');
      await refreshUser();
    } catch (error) {
      showToast(error instanceof Error ? error.message : 'Could not update profile', 'error');
    } finally { setSavingProfile(false); }
  };

  // Edit Listing Modal State
  const [editingListing, setEditingListing] = useState<Listing | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [editPrice, setEditPrice] = useState('');
  const [editQuantity, setEditQuantity] = useState('');
  const [relisting, setRelisting] = useState(false);
  const [editPriceType, setEditPriceType] = useState<ReturnType<typeof priceType>>('Ask seller');
  const [replacementPhotos, setReplacementPhotos] = useState<string[] | null>(null);
  const [readingPhotos, setReadingPhotos] = useState(false);
  const [editDescription, setEditDescription] = useState('');
  const [editPickupSpot, setEditPickupSpot] = useState('');
  const [isUpdating, setIsUpdating] = useState(false);
  const [visibilityBusy, setVisibilityBusy] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const [u, allListings, saved, trades] = await Promise.all([
        getCurrentUser(),
        getMyListings(),
        getWishlist(),
        getTrades()
      ]);
      setUser(u);
      setWishlistItems(saved);
      setTradeHistory(trades);

      if (u) {
        // Current user listings
        const mine = allListings.filter(
          (l) => l.seller.id === u.id
        );
        setMyListings(mine);
      } else {
        setMyListings([]);
      }
    } catch {
      showToast('Error loading student profile data', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  // ----------------------------------------------------------------
  // Listing Actions: Edit, Deactivate, Archive
  // ----------------------------------------------------------------
  const handleOpenEdit = (listing: Listing, relist = false) => {
    setRelisting(relist);
    setEditQuantity(String(relist ? 1 : listing.quantity ?? 0));
    setEditingListing(listing);
    setEditTitle(listing.title);
    setEditPrice(listing.price.toString());
    setEditPriceType(priceType(listing));
    setReplacementPhotos(null);
    setEditDescription(listing.description);
    setEditPickupSpot(listing.campusPickupSpot);
  };

  const handleSaveEdit = async () => {
    if (!editingListing || readingPhotos) return;
    const canChangeStock = editingListing.status === 'Available' || relisting;
    const stockChanged = canChangeStock && (relisting || Number(editQuantity) !== editingListing.quantity);
    if (stockChanged && (!Number.isInteger(Number(editQuantity)) || Number(editQuantity) < 1 || Number(editQuantity) > 100)) {
      showToast('Enter a whole quantity between 1 and 100', 'error'); return;
    }
    setIsUpdating(true);
    try {
      const specs = { ...editingListing.specs };
      if (editPriceType === 'Ask seller') delete specs[PRICE_TYPE_KEY]; else specs[PRICE_TYPE_KEY] = editPriceType;
      const updated = await updateListing(editingListing.id, {
        title: editTitle,
        price: Number(editPrice) || editingListing.price,
        description: editDescription,
        campusPickupSpot: editPickupSpot,
        specs,
        ...(stockChanged ? {quantity: Number(editQuantity)} : {}),
        ...(replacementPhotos ? {images: replacementPhotos} : {})
      });
      if (!updated) throw new Error('Update failed');
      showToast(relisting ? 'Item relisted successfully!' : 'Listing updated successfully!', 'success');
      setEditingListing(null);
      await loadData();
    } catch {
      showToast('Failed to update listing', 'error');
    } finally {
      setIsUpdating(false);
    }
  };

  const handleToggleDeactivate = async (listing: Listing) => {
    if (visibilityBusy) return;
    const active = listing.status === 'Inactive';
    setVisibilityBusy(listing.id);
    try {
      const updated = await deactivateListing(listing.id, active);
      if (!updated || (active ? !['Available', 'Sold'].includes(updated.status) : updated.status !== 'Inactive')) throw new Error('Listing status was not changed');
      setMyListings(items => items.map(item => item.id === updated.id ? updated : item));
      showToast(active ? 'Item reactivated successfully!' : 'Item deactivated successfully!', 'success');
    } catch (error) {
      showToast(error instanceof Error ? error.message : 'Failed to change listing status', 'error');
    } finally {
      setVisibilityBusy(null);
    }
  };

  const handleArchive = async (listingId: string) => {
    if (!window.confirm('Delete this listing permanently from the marketplace? Existing trade and chat history will be retained.')) return;
    try {
      if (!await archiveListing(listingId)) throw new Error('Delete failed');
      setMyListings(items => items.filter(item => item.id !== listingId));
      showToast('Listing deleted successfully.', 'success');
    } catch (error) {
      showToast(error instanceof Error ? error.message : 'Failed to delete listing', 'error');
    }
  };

  const handleRemoveWishlist = async (listingId: string) => {
    await toggleWishlist(listingId);
    showToast('Removed from wishlist', 'info');
    await loadData();
  };

  if (loading) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-6">
        <Skeleton variant="rectangular" className="h-48 w-full rounded-3xl" />
        <Skeleton variant="rectangular" className="h-12 w-80 rounded-2xl" />
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
          <Skeleton variant="card" count={3} />
        </div>
      </div>
    );
  }

  if (!user) return <div className="mx-auto max-w-3xl px-5 py-20"><EmptyState title="Profile unavailable" description="Sign in or retry loading your account." actionLabel="Sign in" onAction={() => navigate('/login')} /><Button variant="outline" onClick={() => { setLoading(true); void loadData(); }}>Retry</Button></div>;

  const tabs = [
    { id: 'details', label: 'Personal details', Icon: UserRound },
    { id: 'orders', label: 'Buying orders', Icon: Package },
    { id: 'listings', label: 'My listings', Icon: Tag },
    { id: 'wishlist', label: 'Saved items', Icon: Heart },
  ] as const;
  const stats = [
    { label: 'Bought', value: tradeHistory.filter(t => t.buyerId === user.id && t.status === 'Completed').reduce((sum, t) => sum + (t.quantity ?? 1), 0) },
    { label: 'Listed', value: myListings.length },
    { label: 'Saved', value: wishlistItems.length },
    { label: 'Trades', value: tradeHistory.filter(t => t.status === 'Completed').length },
  ];
  return (
    <div className="mx-auto max-w-7xl px-5 pt-8 pb-24 md:px-8">
      <header className="rounded-2xl bg-forest-deep p-7 text-cream md:p-9">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center">
          <div className="grid h-16 w-16 shrink-0 place-items-center rounded-full bg-cream font-display text-3xl text-orange">{user.name.trim().charAt(0).toUpperCase() || 'U'}</div>
          <div className="min-w-0 flex-1">
            <h1 className="flex flex-wrap items-center gap-2 font-display text-3xl md:text-4xl">{user.name}{user.isVerified && <ShieldCheck size={22} className="text-[#FFC72C]" aria-label="Verified student" />}</h1>
            <p className="mt-2 break-words text-sm text-cream/80">{user.collegeName} · {user.email}</p>
          </div>
          <div className="grid grid-cols-2 gap-3 text-center sm:grid-cols-4">
            {stats.map(stat => <div key={stat.label} className="min-w-[78px] rounded-2xl bg-paper/10 px-4 py-3"><p className="font-display text-2xl">{stat.value}</p><p className="mt-1 text-[11px] uppercase tracking-wider text-cream/75">{stat.label}</p></div>)}
          </div>
        </div>
      </header>
      <div className="mt-8 grid gap-7 lg:grid-cols-[250px_minmax(0,1fr)]">
        <aside><nav aria-label="Profile sections" className="flex gap-1.5 overflow-x-auto rounded-2xl border border-line bg-paper p-2.5 lg:flex-col">
          {tabs.map(({id,label,Icon}) => <button type="button" key={id} aria-pressed={activeTab === id} onClick={() => setActiveTab(id)} className={`flex shrink-0 items-center gap-3 rounded-xl px-4 py-3.5 text-left text-sm font-medium transition-colors ${activeTab === id ? 'bg-tan text-ink' : 'text-muted hover:bg-cream hover:text-ink'}`}><Icon size={18}/>{label}</button>)}
          <button type="button" onClick={async () => { await logout(); navigate('/login'); }} className="shrink-0 rounded-xl px-4 py-3 text-left text-sm font-medium text-orange hover:bg-cream">Log out</button>
        </nav></aside>
        <section className="min-w-0 rounded-2xl border border-line bg-paper p-6 md:p-8">
          {activeTab === 'details' && <div>
            <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-display text-3xl">Personal details</h2>{!editingProfile && <Button variant="outline" icon={<Edit size={16}/>} onClick={() => { setProfileName(user.name); setProfileBranch(user.branch || ''); setEditingProfile(true); }}>Edit details</Button>}</div>
            {editingProfile ? <form onSubmit={saveProfile} className="mt-6 space-y-5">
              <label className="block text-sm font-medium">Full name<input required maxLength={120} value={profileName} onChange={e => setProfileName(e.target.value)} className="mt-2 w-full rounded-xl border border-line bg-cream px-4 py-3" /></label>
              <label className="block text-sm font-medium">Branch or course<input maxLength={120} value={profileBranch} onChange={e => setProfileBranch(e.target.value)} className="mt-2 w-full rounded-xl border border-line bg-cream px-4 py-3" /></label>
              <p className="text-sm text-muted">College and email are locked to your verified account.</p>
              <div className="flex gap-3"><Button type="submit" isLoading={savingProfile}>Save changes</Button><Button type="button" variant="outline" disabled={savingProfile} onClick={() => setEditingProfile(false)}>Cancel</Button></div>
            </form> : <dl className="mt-7 divide-y divide-line">
              {[
                ['Full name', user.name, false],
                ['Branch or course', user.branch || '—', false],
                ['Hostel or area', user.hostel || '—', false],
                ['College', user.collegeName, true],
                ['College email', user.email, true],
              ].map(([label,value,locked]) => <div key={String(label)} className="flex flex-col gap-2 py-5 sm:flex-row sm:items-center sm:justify-between"><dt className="text-sm text-muted">{label}</dt><dd className="break-all text-sm font-medium sm:text-right">{value}{locked && <span className="ml-2 text-xs font-normal text-muted">(locked)</span>}</dd></div>)}
            </dl>}
            {!editingProfile && <p className="mt-5 border-t border-line pt-4 text-xs text-muted">{profileSaved ? 'Details updated during this session.' : 'Your verified campus profile.'}</p>}
          </div>}

      {/* TAB 1: MY LISTINGS (With Edit, Deactivate, Archive) */}
      {activeTab === 'listings' && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-xl font-semibold text-[#1F1A17]">Manage Your Listings</h2>
              <p className="text-xs text-[#6B625A]">
                Items posted to fellow students at {user.collegeShortName}. Update prices or mark items reserved.
              </p>
            </div>
            <Link to="/sell">
              <Button variant="primary" size="sm" icon={<PlusCircle className="w-3.5 h-3.5" />}>
                Post New Item
              </Button>
            </Link>
          </div>

          {myListings.length > 0 ? (
            <div className="grid grid-cols-1 gap-4">
              {myListings.map((listing) => (
                <div
                  key={listing.id}
                  className="bg-white rounded-2xl p-5 border border-[#E8DFD3] shadow-sm hover:border-[#FFC72C] transition-all flex flex-col justify-between gap-4"
                >
                  <div className="flex items-start gap-4">
                    <ListingImage
                      listing={listing}
                      alt={listing.title}
                      className="w-20 h-20 rounded-2xl object-cover border border-[#EFE6D8] shrink-0"
                    />
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-[#FF7A1A]">
                          {listing.category}
                        </span><PriceTypeBadge listing={listing}/>
                        {/* Status Label */}
                        <StatusBadge status={listing.status} size="sm" />
                      </div>

                      <h3 className="font-extrabold text-sm text-[#1F1A17] truncate">
                        {listing.title}
                      </h3>

                      <div className="flex items-center gap-3 text-xs text-[#6B625A]">
                        <span className="font-semibold text-[#1F1A17]">
                          ₹{listing.price.toLocaleString('en-IN')}
                        </span>
                        <span>·</span>
                        <span>{listing.quantity ?? 0} in stock</span>
                        <span>·</span>
                        <span className="flex items-center gap-1">
                          <MapPin className="w-3 h-3 text-[#FF7A1A]" />
                          <span className="truncate max-w-[120px]">{listing.campusPickupSpot}</span>
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Actions: Edit, Deactivate, Archive */}
                  <div className="pt-3 border-t border-[#F2E7D7] flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      {/* Edit Button */}
                      <Button
                        variant="outline"
                        size="sm"
                        icon={<Edit className="w-3 h-3 text-[#FF7A1A]" />}
                        onClick={() => handleOpenEdit(listing)}
                      >
                        Edit
                      </Button>

                      {listing.status === 'Sold' && <Button variant="primary" size="sm" disabled={visibilityBusy !== null} onClick={() => handleOpenEdit(listing, true)}>Relist</Button>}
                      {/* Deactivate / Reactivate Button */}
                      {(listing.status === 'Available' || listing.status === 'Inactive' || listing.status === 'Sold') && <Button
                        variant="outline"
                        size="sm"
                        disabled={visibilityBusy !== null}
                        icon={<Power className="w-3 h-3 text-[#8C6500]" />}
                        onClick={() => handleToggleDeactivate(listing)}
                      >
                        {visibilityBusy === listing.id ? 'Updating…' : listing.status === 'Inactive' ? 'Reactivate' : 'Deactivate'}
                      </Button>}
                    </div>

                    {/* Archive Button */}
                    <button
                      type="button"
                      onClick={() => handleArchive(listing.id)}
                      title="Delete listing"
                      disabled={visibilityBusy !== null}
                      className="p-2 rounded-xl text-[#E5383B] hover:bg-[#FDE8E8] transition-colors cursor-pointer"
                    >
                      <span className="inline-flex items-center gap-1.5 text-sm"><Trash2 className="w-4 h-4" /> Delete</span>
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No listings yet. Be the first to sell something!"
              description="Have unused textbooks, a lab coat, or a cycle? List it on UniOLX in 2 minutes for direct student handover."
              actionLabel="Post a Listing"
              onAction={() => navigate('/sell')}
            />
          )}
        </div>
      )}

      {/* TAB 2: WISHLIST */}
      {activeTab === 'wishlist' && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-xl font-semibold text-[#1F1A17]">Saved Campus Items</h2>
              <p className="text-xs text-[#6B625A]">
                Items you bookmarked for later consideration or campus trade
              </p>
            </div>
            <Link to="/wishlist">
              <Button variant="outline" size="sm">
                Open Full Wishlist Page →
              </Button>
            </Link>
          </div>

          {wishlistItems.length > 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
              {wishlistItems.map((item) => (
                <ProductCard
                  key={item.id}
                  listing={item}
                  onToggleWishlist={() => handleRemoveWishlist(item.id)}
                />
              ))}
            </div>
          ) : (
            <EmptyState
              title="Wishlist is empty"
              description="Explore campus listings and click the heart icon on any product to save it here."
              actionLabel="Browse Marketplace"
              onAction={() => navigate('/categories')}
            />
          )}
        </div>
      )}

      {/* TAB 3: ORDER HISTORY */}
      {activeTab === 'orders' && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-xl font-semibold text-[#1F1A17]">Buying orders</h2>
              <p className="text-xs text-[#6B625A]">
                Your existing campus handovers and PIN confirmations
              </p>
            </div>
            <Link to="/orders">
              <Button variant="outline" size="sm">
                Open Orders Dashboard →
              </Button>
            </Link>
          </div>

          {tradeHistory.some(t => t.buyerId === user.id) ? (
            <div className="bg-white rounded-3xl border border-[#E8DFD3] shadow-sm divide-y divide-[#F2E7D7] overflow-hidden">
              {tradeHistory.filter(t => t.buyerId === user.id).map((trade) => {
                const isBuyer = user.id === trade.buyerId;
                return (
                  <div
                    key={trade.id}
                    className="p-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 hover:bg-[#FFFDF9] transition-colors"
                  >
                    <div className="flex items-start gap-4 min-w-0">
                      <ListingImage
                        listing={{title:trade.listingTitle, images:[trade.listingImage]}}
                        alt={trade.listingTitle}
                        className="w-14 h-14 rounded-2xl object-cover border border-[#EFE6D8] shrink-0"
                      />
                      <div className="min-w-0 space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="text-[10px] font-mono text-[#8C827A]">
                            #{trade.id.slice(-6).toUpperCase()}
                          </span>
                          <span
                            className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full ${
                              isBuyer
                                ? 'bg-[#FFF3C4] text-[#8C6500]'
                                : 'bg-[#DEF7EC] text-[#03543F]'
                            }`}
                          >
                            {isBuyer ? 'Buying' : 'Selling'}
                          </span>
                          <StatusBadge status={trade.status} size="sm" />
                        </div>
                        <h4 className="font-extrabold text-sm text-[#1F1A17] truncate">
                          {trade.listingTitle}
                        </h4>
                        <div className="flex items-center gap-3 text-xs text-[#6B625A]">
                          <span className="font-bold text-[#1F1A17]">₹{trade.price.toLocaleString('en-IN')}</span>
                          <span>·</span>
                          <span>{trade.pickupSpot}</span>
                        </div>
                      </div>
                    </div>

                    <Link to={`/trades/${trade.id}`}>
                      <Button variant="outline" size="sm" icon={<ExternalLink className="w-3.5 h-3.5" />}>
                        View PIN / Details
                      </Button>
                    </Link>
                  </div>
                );
              })}
            </div>
          ) : (
            <EmptyState
              title="No trade history"
              description="You have not participated in any campus trades yet."
              actionLabel="Browse Marketplace"
              onAction={() => navigate('/categories')}
            />
          )}
        </div>
      )}

        </section>
      </div>

      {/* Edit Listing Modal */}
      <Modal
        isOpen={!!editingListing}
        onClose={() => {if (!readingPhotos && !isUpdating) setEditingListing(null);}}
        title={relisting ? "Relist Campus Item" : "Edit Campus Listing"}
        subtitle={relisting ? "Set the new stock to make this item available again" : "Update listing details and available stock"}
      >
        <div className="space-y-4 py-2">
          <div>
            <label className="block text-xs font-bold uppercase text-[#6B625A] mb-1">
              Title
            </label>
            <input
              type="text"
              value={editTitle}
              onChange={(e) => setEditTitle(e.target.value)}
              className="w-full px-3.5 py-2.5 bg-[#FFFBF2] border border-[#E8DFD3] rounded-2xl text-xs sm:text-sm text-[#1F1A17] outline-none focus:border-[#FF7A1A]"
            />
          </div>

          <div>
            <label className="block text-xs font-bold uppercase text-[#6B625A] mb-1">
              Price (₹)
            </label>
            <input
              type="number"
              value={editPrice}
              onChange={(e) => setEditPrice(e.target.value)}
              className="w-full px-3.5 py-2.5 bg-[#FFFBF2] border border-[#E8DFD3] rounded-2xl text-xs sm:text-sm text-[#1F1A17] outline-none focus:border-[#FF7A1A]"
            />
          </div>

          {(editingListing?.status === 'Available' || relisting) && <div>
            <label htmlFor="edit-quantity" className="block text-xs font-bold uppercase text-[#6B625A] mb-1">Available quantity</label>
            <input id="edit-quantity" type="number" min={1} max={100} step={1} value={editQuantity} onChange={e => setEditQuantity(e.target.value)} className="w-full px-3.5 py-2.5 bg-[#FFFBF2] border border-[#E8DFD3] rounded-2xl text-sm" />
            <p className="mt-1 text-xs text-muted">{relisting ? 'New stock will make this listing available again. Previous trades are retained.' : 'Number of units currently available for sale.'}</p>
          </div>}
          {editingListing?.status === 'Sold' && !relisting && <p className="text-xs text-muted">This item is sold. Use Relist to add new stock.</p>}
          {editingListing?.status === 'Inactive' && <p className="text-xs text-muted">Reactivate this item before changing stock.</p>}
          <div>
            <label className="block text-xs font-bold uppercase text-[#6B625A] mb-1" htmlFor="edit-price-type">Price negotiability</label>
            <select id="edit-price-type" className="w-full px-3.5 py-2.5 bg-[#FFFBF2] border border-[#E8DFD3] rounded-2xl text-sm" value={editPriceType} onChange={e=>setEditPriceType(e.target.value as ReturnType<typeof priceType>)}>
              <option>Ask seller</option><option>Negotiable</option><option>Fixed price</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-bold uppercase text-[#6B625A] mb-1" htmlFor="edit-photos">Replace listing photos (optional)</label>
            <input id="edit-photos" type="file" multiple accept="image/jpeg,image/png,image/webp" disabled={readingPhotos} className="w-full text-xs" onChange={async e=>{
              const files=Array.from(e.target.files || []);
              if(!files.length)return;
              if(files.length>5 || files.some(f=>!['image/jpeg','image/png','image/webp'].includes(f.type)||f.size>2*1024*1024)){showToast('Choose up to 5 JPEG, PNG or WebP photos, maximum 2 MB each','error');e.target.value='';return;}
              setReadingPhotos(true);
              try{setReplacementPhotos(await Promise.all(files.map(file=>new Promise<string>((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result));reader.onerror=reject;reader.readAsDataURL(file);}))))}catch{showToast('Could not read photos','error')}finally{setReadingPhotos(false)}
            }}/>
            <p className="mt-1 text-xs text-muted">{replacementPhotos ? `${replacementPhotos.length} new photos selected. These replace all existing photos when saved.` : 'Leave blank to keep existing photos. Upload actual item photos to restore missing images.'}</p>
          </div>
          <div>
            <label className="block text-xs font-bold uppercase text-[#6B625A] mb-1">
              Campus Handover Landmark
            </label>
            <input
              type="text"
              value={editPickupSpot}
              onChange={(e) => setEditPickupSpot(e.target.value)}
              className="w-full px-3.5 py-2.5 bg-[#FFFBF2] border border-[#E8DFD3] rounded-2xl text-xs sm:text-sm text-[#1F1A17] outline-none focus:border-[#FF7A1A]"
            />
          </div>

          <div>
            <label className="block text-xs font-bold uppercase text-[#6B625A] mb-1">
              Description
            </label>
            <textarea
              rows={3}
              value={editDescription}
              onChange={(e) => setEditDescription(e.target.value)}
              className="w-full px-3.5 py-2.5 bg-[#FFFBF2] border border-[#E8DFD3] rounded-2xl text-xs sm:text-sm text-[#1F1A17] outline-none focus:border-[#FF7A1A] resize-none"
            />
          </div>

          <div className="flex gap-3 pt-2">
            <Button
              variant="outline"
              fullWidth
              disabled={readingPhotos || isUpdating}
              onClick={() => setEditingListing(null)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              fullWidth
              isLoading={isUpdating}
              disabled={readingPhotos}
              onClick={handleSaveEdit}
            >
              {relisting ? "Relist Item" : "Save Changes"}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};

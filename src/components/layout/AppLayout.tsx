import React, { useState, useEffect } from 'react';
import { Outlet, Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Sparkles,
  ShoppingBag,
  MessageSquare,
  Package,
  PlusCircle,
  Bell,
  Heart,
  ChevronDown,
  ShieldCheck,
  Menu,
  X,
  Compass,
  KeyRound
} from 'lucide-react';
import {
  getNotifications,
  getColleges,
  getConversations,
  isBackendConfigured,
  NOTIFICATIONS_CHANGED_EVENT
} from '../../api';
import { User, NotificationItem, College } from '../../types';
import { useAuth } from '../../context/AuthContext';
import { CollegeSelectorModal } from '../ui/CollegeSelectorModal';
import { CampusBuddySearch } from '../ui/CampusBuddySearch';
import { Modal } from '../ui/Modal';
import { CampusDoodleBicycle, CampusDoodleBook, CampusDoodleChai } from '../ui/CampusDoodles';

export const AppLayout: React.FC = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { user, logout, setSelectedCollege } = useAuth();
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [isCollegeModalOpen, setIsCollegeModalOpen] = useState(false);
  const [isAiModalOpen, setIsAiModalOpen] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [isProfileDropdownOpen, setIsProfileDropdownOpen] = useState(false);

  const isMessagesPage = location.pathname.startsWith('/messages');
  const isSearchPage = location.pathname.startsWith('/search');
  const isChatOrSearch = isMessagesPage || isSearchPage;
  const isMobileChatActive =
    (isMessagesPage && (Boolean(searchParams.get('conv')) || Boolean(searchParams.get('listingId')))) || isSearchPage;

  const [unreadChatCount, setUnreadChatCount] = useState(0);

  // Bell and Messages badge come from real data. They refresh when you move to another page, when the
  // Notifications page changes something, and (real server only) every 15 seconds while the tab is visible.
  useEffect(() => {
    let cancelled = false;
    const refresh = () => {
      if (document.hidden) return;
      getNotifications()
        .then((list) => {
          if (!cancelled) setNotifications(list);
        })
        .catch(() => {});
      getConversations()
        .then((list) => {
          if (!cancelled) setUnreadChatCount(list.reduce((sum, c) => sum + (c.unreadCount || 0), 0));
        })
        .catch(() => {});
    };
    refresh();
    window.addEventListener(NOTIFICATIONS_CHANGED_EVENT, refresh);
    document.addEventListener('visibilitychange', refresh);
    const timer = isBackendConfigured() ? setInterval(refresh, 15000) : undefined;
    return () => {
      cancelled = true;
      window.removeEventListener(NOTIFICATIONS_CHANGED_EVENT, refresh);
      document.removeEventListener('visibilitychange', refresh);
      if (timer) clearInterval(timer);
    };
  }, [location.pathname]);

  const unreadNotifsCount = notifications.filter((n) => !n.read).length;

  const handleSelectCollege = (col: College) => {
    setSelectedCollege(col);
  };

  const navLinks = [
    { label: 'Home', path: '/' },
    { label: 'Categories', path: '/categories' },
    { label: 'Messages', path: '/messages', badge: unreadChatCount > 0 ? String(unreadChatCount) : undefined },
    { label: 'My Orders', path: '/orders' }
  ];

  const handleAiSearch = (query: string) => {
    setIsAiModalOpen(false);
    navigate(`/search?q=${encodeURIComponent(query)}`);
  };

  return (
    <div
      className={`min-h-screen flex flex-col bg-[#FFF8EC] text-[#1F1A17] font-sans selection:bg-[#FFC72C]/40 ${
        isMessagesPage ? 'h-[100dvh] max-h-[100dvh] overflow-hidden' : ''
      }`}
    >
      <header className="shrink-0 sticky top-0 z-40 bg-cream border-b border-line">
        <div className="mx-auto grid h-20 max-w-7xl grid-cols-[1fr_auto_1fr] items-center gap-2 px-4 md:px-8">
          <nav className="hidden md:flex items-center gap-5 text-sm font-medium">
            <Link to="/" className="hover:text-orange">Home</Link><Link to="/categories" className="hover:text-orange">Shop</Link><Link to="/sell" className="hover:text-orange">Sell</Link>
            <button onClick={() => setIsCollegeModalOpen(true)} className="hidden xl:flex items-center gap-1 text-muted"><Compass size={15}/>{user?.collegeShortName}<ChevronDown size={13}/></button>
          </nav>
          <button className="md:hidden justify-self-start p-2" aria-label="Menu" onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}><Menu size={22}/></button>
          <Link to="/" aria-label="UniOLX home" className="justify-self-center"><img src={`${import.meta.env.BASE_URL}design/logo.webp`} alt="UniOLX" className="h-16 w-auto mix-blend-multiply"/></Link>
          <div className="flex items-center justify-end gap-1">
            <button title="Campus Buddy AI" onClick={() => setIsAiModalOpen(true)} className="hidden lg:grid h-10 w-10 place-items-center rounded-full hover:bg-tan"><Sparkles size={19}/></button>
            <Link to="/messages" aria-label="Messages" className="relative grid h-10 w-10 place-items-center rounded-full hover:bg-tan"><MessageSquare size={19}/>{unreadChatCount>0&&<span className="absolute top-0 right-0 rounded-full bg-orange text-white text-[10px] px-1.5">{unreadChatCount}</span>}</Link>
            <Link to="/wishlist" aria-label="Wishlist" className="hidden sm:grid h-10 w-10 place-items-center rounded-full hover:bg-tan"><Heart size={19}/></Link>
            <Link to="/notifications" aria-label="Notifications" className="hidden sm:grid relative h-10 w-10 place-items-center rounded-full hover:bg-tan"><Bell size={19}/>{unreadNotifsCount>0&&<span className="absolute top-0 right-0 rounded-full bg-orange text-white text-[10px] px-1.5">{unreadNotifsCount}</span>}</Link>
            <div className="relative"><button aria-label="Account menu" onClick={() => setIsProfileDropdownOpen(!isProfileDropdownOpen)} className="grid h-10 w-10 place-items-center rounded-full hover:bg-tan"><img src={user?.avatar} alt="Account" className="h-7 w-7 rounded-full object-cover"/></button>
            {isProfileDropdownOpen&&<div className="absolute right-0 top-12 w-48 rounded-xl border bg-paper p-2 shadow-lg text-sm">{[{label:'Profile',path:'/profile'}].map(l=><Link key={l.path} to={l.path} onClick={()=>setIsProfileDropdownOpen(false)} className="block p-2 hover:bg-cream rounded-lg">{l.label}</Link>)}<button className="block w-full text-left p-2" onClick={()=>{setIsProfileDropdownOpen(false);setIsCollegeModalOpen(true)}}>Switch campus</button><button className="block w-full text-left p-2 text-orange" onClick={async()=>{await logout();navigate('/login')}}>Log out</button></div>}</div>
          </div>
        </div>
        {isMobileMenuOpen&&<nav className="md:hidden grid grid-cols-2 gap-2 px-4 pb-4 text-sm">{[...navLinks,{label:'Sell',path:'/sell'},{label:'Wishlist',path:'/wishlist'},{label:'Notifications',path:'/notifications'}].map(l=><Link key={l.path} to={l.path} onClick={()=>setIsMobileMenuOpen(false)} className="p-3 rounded-lg bg-paper">{l.label}</Link>)}<button onClick={()=>{setIsMobileMenuOpen(false);setIsAiModalOpen(true)}}>Campus Buddy AI</button><button onClick={()=>{setIsMobileMenuOpen(false);setIsCollegeModalOpen(true)}}>Switch campus</button></nav>}
      </header>

      {/* Main Outlet Body */}
      <main
        className={`flex-1 min-h-0 ${
          isChatOrSearch
            ? 'h-[calc(100dvh-5rem)] max-h-[calc(100dvh-5rem)] overflow-hidden flex flex-col'
            : 'pb-24 md:pb-0'
        }`}
      >
        <Outlet />
      </main>

      {/* UniOLX Footer (suppressed on Messages and Search pages) */}
      {!isChatOrSearch && (
        <footer className="mt-20 bg-[#FFE2BF] border-t border-line pt-12 pb-8">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-8 pb-10 border-b border-[#F2E7D7]">
            {/* Col 1: Brand & Safety */}
            <div className="md:col-span-1 space-y-3">
              <Link to="/" className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-[#FF7A1A] to-[#FFC72C] flex items-center justify-center text-white">
                  <ShoppingBag className="w-4 h-4" />
                </div>
                <span className="font-extrabold text-lg text-[#1F1A17]">
                  UniOLX
                </span>
              </Link>
              <p className="text-xs text-[#6B625A] leading-relaxed">
                The student-only marketplace verified by institutional .edu.in emails. Safe, in-person campus pickups with 4-digit PIN guarantee.
              </p>
              <div className="flex items-center gap-2 pt-1 text-[#6B625A]">
                <CampusDoodleBicycle className="w-5 h-5 text-[#FF7A1A]" />
                <CampusDoodleBook className="w-5 h-5 text-[#FFC72C]" />
                <CampusDoodleChai className="w-5 h-5 text-[#E5383B]" />
              </div>
            </div>

            {/* Col 2: Top Colleges */}
            <div>
              <h4 className="text-xs font-bold uppercase tracking-wider text-[#1F1A17] mb-3">
                13 Verified Campuses
              </h4>
              <ul className="space-y-1.5 text-xs text-[#6B625A]">
                <li>RVCE · BMSCE · MSRIT</li>
                <li>IISc Bangalore · NITK Surathkal</li>
                <li>IIT Dharwad · IIT Bombay · IIT Delhi</li>
                <li>PES · DSCE · UVCE · Christ · BVB</li>
              </ul>
            </div>

            {/* Col 3: Student Safety Trade */}
            <div>
              <h4 className="text-xs font-bold uppercase tracking-wider text-[#1F1A17] mb-3">
                Safe Campus Trades
              </h4>
              <ul className="space-y-1.5 text-xs text-[#6B625A]">
                <li className="flex items-center gap-1.5">
                  <span className="text-[#10B981]">✓</span> Verified institutional email only
                </li>
                <li className="flex items-center gap-1.5">
                  <span className="text-[#10B981]">✓</span> Designated campus pickup spots
                </li>
                <li className="flex items-center gap-1.5">
                  <span className="text-[#10B981]">✓</span> 4-digit PIN confirmation
                </li>
                <li className="flex items-center gap-1.5">
                  <span className="text-[#10B981]">✓</span> Zero spam or outside sellers
                </li>
              </ul>
            </div>

            {/* Col 4: Quick Links */}
            <div>
              <h4 className="text-xs font-bold uppercase tracking-wider text-[#1F1A17] mb-3">
                Platform Links
              </h4>
              <ul className="space-y-2 text-xs font-medium text-[#6B625A]">
                <li>
                  <Link to="/categories" className="hover:text-[#1F1A17]">Browse All Categories</Link>
                </li>
                <li>
                  <Link to="/orders" className="hover:text-[#1F1A17]">My Orders & PIN Verification</Link>
                </li>
                <li>
                  <Link to="/auth/college-select" className="hover:text-[#1F1A17]">Campus Verification Portal</Link>
                </li>
              </ul>
            </div>
          </div>

          <div className="pt-6 flex flex-col sm:flex-row items-center justify-between text-xs text-[#8C827A] gap-3">
            <p>© 2026 UniOLX. Built with pride for Indian college students.</p>
            <div className="flex items-center gap-4">
              <span>Zero Dark Blue Guarantee</span>
              <span>•</span>
              <span className="text-[#10B981] font-semibold">100% Student Verified</span>
            </div>
          </div>
        </div>
      </footer>
      )}

      {/* College Switcher Modal */}
      <CollegeSelectorModal
        isOpen={isCollegeModalOpen}
        onClose={() => setIsCollegeModalOpen(false)}
        selectedCollegeId={user?.collegeId || 'rvce'}
        onSelectCollege={handleSelectCollege}
      />

      {/* Quick AI Search Modal */}
      <Modal
        isOpen={isAiModalOpen}
        onClose={() => setIsAiModalOpen(false)}
        title="Campus Buddy AI"
        subtitle="AI-powered search for your campus marketplace"
        maxWidth="2xl"
      >
        <CampusBuddySearch overlay campusName={user?.collegeShortName} onSearch={handleAiSearch} />
      </Modal>

      {/* Mobile Sticky Bottom Navigation Bar (hidden on Messages page when viewing conversation) */}
      {(!isMessagesPage || !isMobileChatActive) && (
        <nav
          aria-label="Mobile Navigation"
          className="md:hidden fixed bottom-0 left-0 right-0 z-40 bg-white/95 backdrop-blur-md border-t-2 border-[#EFE6D8] px-2 py-1.5 shadow-lg flex items-center justify-around pb-[env(safe-area-inset-bottom,6px)]"
        >
        <Link
          to="/"
          className={`flex flex-col items-center gap-0.5 py-1 px-2.5 rounded-xl transition-colors ${
            location.pathname === '/' ? 'text-[#FF7A1A]' : 'text-[#6B625A] hover:text-[#1F1A17]'
          }`}
        >
          <ShoppingBag className="w-5 h-5" />
          <span className="text-[10px] font-bold">Home</span>
        </Link>

        <Link
          to="/categories"
          className={`flex flex-col items-center gap-0.5 py-1 px-2.5 rounded-xl transition-colors ${
            location.pathname === '/categories' ? 'text-[#FF7A1A]' : 'text-[#6B625A] hover:text-[#1F1A17]'
          }`}
        >
          <Compass className="w-5 h-5" />
          <span className="text-[10px] font-bold">Browse</span>
        </Link>

        {/* Center Floating Sell Button */}
        <Link
          to="/sell"
          className="-mt-5 bg-gradient-to-tr from-[#FF7A1A] to-[#FFC72C] text-white p-3 rounded-full shadow-lg shadow-[#FF7A1A]/30 flex flex-col items-center justify-center hover:scale-105 active:scale-95 transition-all border-2 border-white"
          aria-label="Sell an item"
        >
          <PlusCircle className="w-6 h-6" />
          <span className="text-[8px] font-semibold tracking-wider uppercase">SELL</span>
        </Link>

        <Link
          to="/messages"
          className={`relative flex flex-col items-center gap-0.5 py-1 px-2.5 rounded-xl transition-colors ${
            location.pathname === '/messages' ? 'text-[#FF7A1A]' : 'text-[#6B625A] hover:text-[#1F1A17]'
          }`}
        >
          <MessageSquare className="w-5 h-5" />
          <span className="text-[10px] font-bold">Chats</span>
          <span className="absolute top-1 right-2 w-2 h-2 rounded-full bg-[#FF7A1A]" />
        </Link>

        <Link
          to="/orders"
          className={`flex flex-col items-center gap-0.5 py-1 px-2.5 rounded-xl transition-colors ${
            location.pathname.startsWith('/orders') || location.pathname.startsWith('/trades')
              ? 'text-[#FF7A1A]'
              : 'text-[#6B625A] hover:text-[#1F1A17]'
          }`}
        >
          <KeyRound className="w-5 h-5" />
          <span className="text-[10px] font-bold">Orders</span>
        </Link>

        <Link
          to="/profile"
          className={`flex flex-col items-center gap-0.5 py-1 px-2.5 rounded-xl transition-colors ${
            location.pathname === '/profile' ? 'text-[#FF7A1A]' : 'text-[#6B625A] hover:text-[#1F1A17]'
          }`}
        >
          {user?.avatar ? (
            <img
              src={user.avatar}
              alt={user.name}
              className={`w-5 h-5 rounded-full object-cover border ${
                location.pathname === '/profile' ? 'border-[#FF7A1A]' : 'border-[#EFE6D8]'
              }`}
            />
          ) : (
            <ShieldCheck className="w-5 h-5" />
          )}
          <span className="text-[10px] font-bold">Profile</span>
        </Link>
      </nav>
      )}
    </div>
  );
};

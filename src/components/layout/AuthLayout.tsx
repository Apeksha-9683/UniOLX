import React from 'react';
import { Outlet, Link, Navigate } from 'react-router-dom';
import { ShoppingBag, ShieldCheck } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import {
  CampusDoodleBicycle,
  CampusDoodleBook,
  CampusDoodleChai,
  CampusDoodleHostelLamp
} from '../ui/CampusDoodles';

export const AuthLayout: React.FC = () => {
  const { user, isAuthenticated, isVerified, loading } = useAuth();

  // If already logged in and email verified, redirect to home marketplace
  if (!loading && isAuthenticated && isVerified) {
    return <Navigate to="/" replace />;
  }
  return <div className="min-h-screen flex flex-col bg-cream text-ink">
    <header className="h-20 flex items-center justify-center border-b border-line"><Link to="/"><img src={`${import.meta.env.BASE_URL}design/logo.webp`} alt="UniOLX" className="h-16 mix-blend-multiply"/></Link></header>
    <main className="relative flex-1 flex items-center min-h-[calc(100vh-5rem)] py-12">
      <img src={`${import.meta.env.BASE_URL}design/campus-building.jpg`} alt="" className="absolute inset-0 w-full h-full object-cover"/><div className="absolute inset-0 bg-gradient-to-r from-black/70 via-black/35 to-black/10"/>
      <div className="relative mx-auto grid w-full max-w-7xl items-center gap-10 px-5 md:px-8 lg:grid-cols-[1fr_500px]"><div className="hidden lg:block text-white"><h1 className="font-display text-7xl leading-tight">Buy. Sell.<br/>Exchange.</h1><p className="mt-5 text-lg">Your campus marketplace</p><div className="mt-4 h-1 w-24 bg-orange rounded-full"/></div><Outlet/></div>
    </main></div>;
};

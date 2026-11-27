import { ReactNode } from 'react';
import { BrandLogo } from '../components/BrandLogo';

interface MainLayoutProps {
  children: ReactNode;
  headerRight?: ReactNode;
  maxWidthClass?: string;
  brandTo?: string;
}

export function MainLayout({
  children,
  headerRight,
  maxWidthClass = 'max-w-7xl',
  brandTo = '/',
}: MainLayoutProps) {
  return (
    <div className="min-h-screen cyber-grid-bg flex flex-col">
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#060812]/85 backdrop-blur-md">
        <div className={`mx-auto ${maxWidthClass} px-4 py-3 flex items-center justify-between gap-3`}>
          <BrandLogo to={brandTo} />
          {headerRight && <div className="flex items-center gap-2 sm:gap-3">{headerRight}</div>}
        </div>
      </header>
      <main className={`mx-auto w-full ${maxWidthClass} flex-1 px-3 sm:px-6 py-4 sm:py-6`}>
        {children}
      </main>
    </div>
  );
}

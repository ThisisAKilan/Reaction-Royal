import { Zap } from 'lucide-react';
import { Link } from 'react-router-dom';

interface BrandLogoProps {
  compact?: boolean;
  to?: string;
}

export function BrandLogo({ compact = false, to = '/' }: BrandLogoProps) {
  return (
    <Link to={to} className="inline-flex items-center gap-2.5 group focus:outline-none">
      <div className="relative flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-purple-500 via-fuchsia-500 to-cyan-400 p-[1px] shadow-lg shadow-purple-500/25">
        <div className="flex h-full w-full items-center justify-center rounded-[11px] bg-[#0a0f1f]">
          <Zap className="h-5 w-5 text-cyan-300 group-hover:scale-110 transition-transform" />
        </div>
      </div>
      {!compact && (
        <div className="leading-none">
          <div className="font-display text-lg font-extrabold tracking-tight text-white">
            REACTION <span className="text-transparent bg-clip-text bg-gradient-to-r from-purple-400 to-cyan-300">ROYALE</span>
          </div>
          <div className="text-[11px] font-medium tracking-wider text-slate-400 uppercase mt-0.5">
            Visual Search Arena
          </div>
        </div>
      )}
    </Link>
  );
}

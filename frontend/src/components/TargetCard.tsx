import { Target } from 'lucide-react';
import { ButtonColour } from '../types/game';
import { getColourStyle } from '../utils/colors';

interface TargetCardProps {
  targetNumber?: number | null;
  targetColour?: ButtonColour | null;
  revealed: boolean;
  countdownSecondsLeft?: number | null;
}

export function TargetCard({
  targetNumber,
  targetColour,
  revealed,
  countdownSecondsLeft,
}: TargetCardProps) {
  if (!revealed || targetNumber === null || targetNumber === undefined || !targetColour) {
    return (
      <div
        data-testid="target-card-waiting"
        className="neon-card rounded-2xl p-4 sm:p-5 text-center border-cyan-400/40"
      >
        <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-cyan-300 mb-1">
          <Target className="h-4 w-4" />
          Get Ready
        </div>
        <div className="font-display text-2xl sm:text-4xl font-extrabold text-white">
          {countdownSecondsLeft !== null && countdownSecondsLeft !== undefined && countdownSecondsLeft > 0
            ? `ROUND STARTS IN ${countdownSecondsLeft.toFixed(1)}s`
            : 'PREPARING TARGET...'}
        </div>
        <p className="text-xs sm:text-sm text-slate-300 mt-1">
          Do not tap before start — early taps trigger a -25 pt False Start!
        </p>
      </div>
    );
  }

  const style = getColourStyle(targetColour);

  return (
    <div
      data-testid="target-card"
      className="neon-card rounded-2xl p-3 sm:p-5 border-2 border-cyan-400/50 shadow-lg shadow-cyan-500/10"
    >
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs sm:text-sm font-extrabold uppercase tracking-widest text-cyan-300">
          <Target className="h-4 w-4 sm:h-5 sm:w-5" />
          <span>FIND THIS BUTTON!</span>
        </div>

        <div className="flex items-center gap-3 sm:gap-4">
          <div
            className="h-9 w-9 sm:h-11 sm:w-11 rounded-xl border-2 border-white/60 shadow-inner"
            style={{ backgroundColor: style.swatchHex }}
            aria-label={`Target colour swatch ${style.label}`}
          />
          <div
            className={`inline-flex items-center gap-3 rounded-xl px-4 py-2 sm:px-6 sm:py-2.5 border-2 shadow-md ${style.bg} ${style.border} ${style.text}`}
          >
            <span className="font-display text-lg sm:text-2xl font-extrabold tracking-wide">
              {style.label}
            </span>
            <span className="font-mono text-2xl sm:text-4xl font-black leading-none">
              {targetNumber}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

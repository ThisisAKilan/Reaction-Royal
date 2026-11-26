import { PuzzleButton } from '../types/game';
import { getColourStyle } from '../utils/colors';

interface ThirtyButtonGridProps {
  buttons: PuzzleButton[];
  disabled: boolean;
  selectedButtonId?: string | null;
  onSelectButton: (button: PuzzleButton) => void;
}

/**
 * Renders the exact 30-button visual search grid:
 * - Mobile: 5 columns x 6 rows
 * - Desktop / Tablet (sm+): 6 columns x 5 rows
 * Never highlights or blinks the correct answer.
 * Keeps button order fixed throughout the round.
 */
export function ThirtyButtonGrid({
  buttons,
  disabled,
  selectedButtonId,
  onSelectButton,
}: ThirtyButtonGridProps) {
  const ordered = [...buttons].sort((a, b) => a.position - b.position);

  return (
    <div
      data-testid="thirty-button-grid"
      className="grid grid-cols-5 sm:grid-cols-6 gap-2 sm:gap-3 w-full max-w-full"
    >
      {ordered.map((btn) => {
        const style = getColourStyle(btn.colour);
        const isSelected = selectedButtonId === btn.button_id;

        return (
          <button
            key={btn.button_id}
            type="button"
            disabled={disabled}
            data-testid={`grid-button-${btn.position}`}
            data-button-id={btn.button_id}
            data-colour={btn.colour}
            data-number={btn.number}
            onClick={() => onSelectButton(btn)}
            aria-label={`${btn.colour} ${btn.number}`}
            className={`touch-tile relative flex flex-col items-center justify-center rounded-xl sm:rounded-2xl border-2 h-14 sm:h-20 md:h-24 font-mono font-extrabold shadow-md transition-transform duration-75 ${
              style.bg
            } ${style.border} ${style.text} ${
              disabled
                ? 'opacity-65 cursor-not-allowed'
                : 'active:scale-95 cursor-pointer hover:brightness-110'
            } ${isSelected ? 'ring-4 ring-white scale-95' : ''}`}
          >
            <span className="text-xl sm:text-3xl md:text-4xl leading-none tracking-tight">
              {btn.number}
            </span>
            <span className="text-[9px] sm:text-[10px] font-sans font-bold uppercase tracking-wider opacity-85 mt-1">
              {btn.colour}
            </span>
          </button>
        );
      })}
    </div>
  );
}

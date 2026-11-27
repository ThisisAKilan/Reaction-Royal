import { PuzzleButton } from '../types/game';
import { getColourStyle } from '../utils/colors';

interface FortyButtonGridProps {
  buttons: PuzzleButton[];
  disabled: boolean;
  selectedButtonId?: string | null;
  onSelectButton: (button: PuzzleButton) => void;
}

/**
 * Renders exactly 40 interactive buttons:
 * - Mobile: 5 columns x 8 rows
 * - Tablet / desktop: 8 columns x 5 rows
 * Never highlights or blinks the correct answer.
 * Keeps button order fixed throughout the round.
 */
export function FortyButtonGrid({
  buttons,
  disabled,
  selectedButtonId,
  onSelectButton,
}: FortyButtonGridProps) {
  const ordered = [...buttons].sort((a, b) => a.position - b.position);

  return (
    <div
      data-testid="forty-button-grid"
      className="grid grid-cols-5 sm:grid-cols-8 gap-1.5 sm:gap-2 w-full max-w-full"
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
            className={`touch-tile relative flex min-h-11 flex-col items-center justify-center rounded-lg sm:rounded-xl border-2 h-11 sm:h-14 md:h-16 lg:h-20 font-mono font-extrabold shadow-md transition-transform duration-75 ${
              style.bg
            } ${style.border} ${style.text} ${
              disabled
                ? 'opacity-65 cursor-not-allowed'
                : 'active:scale-95 cursor-pointer hover:brightness-110'
            } ${isSelected ? 'ring-4 ring-white scale-95' : ''}`}
          >
            <span className="text-base sm:text-2xl md:text-3xl leading-none tracking-tight">
              {btn.number}
            </span>
            <span className="text-[7px] sm:text-[9px] font-sans font-bold uppercase tracking-wider opacity-85 mt-0.5">
              {btn.colour}
            </span>
          </button>
        );
      })}
    </div>
  );
}

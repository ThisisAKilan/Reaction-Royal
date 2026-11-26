import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { TargetCard } from '../components/TargetCard';
import { ThirtyButtonGrid } from '../components/ThirtyButtonGrid';
import { LandingPage } from '../pages/LandingPage';
import { ButtonColour, PuzzleButton } from '../types/game';

const COLOURS: ButtonColour[] = [
  'RED',
  'BLUE',
  'GREEN',
  'YELLOW',
  'PURPLE',
  'ORANGE',
  'PINK',
  'CYAN',
];

function makeSampleGrid(): PuzzleButton[] {
  return Array.from({ length: 30 }, (_, idx) => ({
    button_id: `btn_${idx}`,
    number: 10 + idx,
    colour: COLOURS[idx % COLOURS.length],
    position: idx,
    row: Math.floor(idx / 6),
    column: idx % 6,
  }));
}

describe('Reaction Royale Frontend Components', () => {
  it('renders exactly 30 buttons with numbers and colours and handles click', () => {
    const grid = makeSampleGrid();
    const onSelect = vi.fn();
    render(<ThirtyButtonGrid buttons={grid} disabled={false} onSelectButton={onSelect} />);

    const container = screen.getByTestId('thirty-button-grid');
    const buttons = container.querySelectorAll('button');
    expect(buttons).toHaveLength(30);

    fireEvent.click(screen.getByTestId('grid-button-5'));
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith(grid[5]);
  });

  it('disables all 30 buttons once attempt is consumed', () => {
    const grid = makeSampleGrid();
    const onSelect = vi.fn();
    render(
      <ThirtyButtonGrid
        buttons={grid}
        disabled={true}
        selectedButtonId="btn_2"
        onSelectButton={onSelect}
      />
    );

    const buttons = screen.getByTestId('thirty-button-grid').querySelectorAll('button');
    buttons.forEach((b) => expect(b).toBeDisabled());
  });

  it('renders TargetCard with FIND THIS BUTTON!, colour, and number', () => {
    render(<TargetCard targetNumber={42} targetColour="BLUE" revealed={true} />);
    expect(screen.getByText('FIND THIS BUTTON!')).toBeInTheDocument();
    expect(screen.getByText('BLUE')).toBeInTheDocument();
    expect(screen.getByText('42')).toBeInTheDocument();
  });

  it('renders LandingPage with Create Competition and Join Room controls', () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );
    expect(screen.getAllByText(/Create Competition/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByPlaceholderText(/Room ID/i)).toBeInTheDocument();
  });
});

import { ButtonColour } from '../types/game';

export interface ColourStyle {
  label: string;
  bg: string;
  border: string;
  text: string;
  badgeBg: string;
  swatchHex: string;
}

export const BUTTON_COLOUR_STYLES: Record<ButtonColour, ColourStyle> = {
  RED: {
    label: 'RED',
    bg: 'bg-red-600 hover:bg-red-500 active:bg-red-700',
    border: 'border-red-300/60',
    text: 'text-white',
    badgeBg: 'bg-red-600',
    swatchHex: '#dc2626',
  },
  BLUE: {
    label: 'BLUE',
    bg: 'bg-blue-600 hover:bg-blue-500 active:bg-blue-700',
    border: 'border-blue-300/60',
    text: 'text-white',
    badgeBg: 'bg-blue-600',
    swatchHex: '#2563eb',
  },
  GREEN: {
    label: 'GREEN',
    bg: 'bg-emerald-600 hover:bg-emerald-500 active:bg-emerald-700',
    border: 'border-emerald-300/60',
    text: 'text-white',
    badgeBg: 'bg-emerald-600',
    swatchHex: '#059669',
  },
  YELLOW: {
    label: 'YELLOW',
    bg: 'bg-amber-400 hover:bg-amber-300 active:bg-amber-500',
    border: 'border-amber-200/80',
    text: 'text-slate-950',
    badgeBg: 'bg-amber-400',
    swatchHex: '#fbbf24',
  },
  PURPLE: {
    label: 'PURPLE',
    bg: 'bg-purple-600 hover:bg-purple-500 active:bg-purple-700',
    border: 'border-purple-300/60',
    text: 'text-white',
    badgeBg: 'bg-purple-600',
    swatchHex: '#9333ea',
  },
  ORANGE: {
    label: 'ORANGE',
    bg: 'bg-orange-500 hover:bg-orange-400 active:bg-orange-600',
    border: 'border-orange-200/70',
    text: 'text-slate-950',
    badgeBg: 'bg-orange-500',
    swatchHex: '#f97316',
  },
  PINK: {
    label: 'PINK',
    bg: 'bg-pink-500 hover:bg-pink-400 active:bg-pink-600',
    border: 'border-pink-200/70',
    text: 'text-white',
    badgeBg: 'bg-pink-500',
    swatchHex: '#ec4899',
  },
  CYAN: {
    label: 'CYAN',
    bg: 'bg-cyan-400 hover:bg-cyan-300 active:bg-cyan-500',
    border: 'border-cyan-100/80',
    text: 'text-slate-950',
    badgeBg: 'bg-cyan-400',
    swatchHex: '#22d3ee',
  },
};

export function getColourStyle(colour?: string | null): ColourStyle {
  const key = (colour || 'BLUE').toUpperCase() as ButtonColour;
  return BUTTON_COLOUR_STYLES[key] || BUTTON_COLOUR_STYLES.BLUE;
}

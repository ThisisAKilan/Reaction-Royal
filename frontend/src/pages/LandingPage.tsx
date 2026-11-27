import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, Crosshair, QrCode, ShieldCheck, Trophy, Users, Zap } from 'lucide-react';
import { MainLayout } from '../layouts/MainLayout';

const SAMPLE_TILES = [
  { num: 42, bg: 'bg-blue-600', text: 'text-white', label: 'BLUE' },
  { num: 17, bg: 'bg-red-600', text: 'text-white', label: 'RED' },
  { num: 83, bg: 'bg-emerald-600', text: 'text-white', label: 'GREEN' },
  { num: 29, bg: 'bg-amber-400', text: 'text-slate-950', label: 'YELLOW' },
  { num: 56, bg: 'bg-purple-600', text: 'text-white', label: 'PURPLE' },
  { num: 11, bg: 'bg-cyan-400', text: 'text-slate-950', label: 'CYAN' },
];

export function LandingPage() {
  const navigate = useNavigate();
  const [roomInput, setRoomInput] = useState('');
  const [roomError, setRoomError] = useState<string | null>(null);

  function handleJoinSubmit(e: FormEvent) {
    e.preventDefault();
    const cleaned = roomInput.trim().toUpperCase();
    if (!cleaned) {
      setRoomError('Enter a Room ID (e.g. RR-X7K29P).');
      return;
    }
    const normalized = cleaned.startsWith('RR-') ? cleaned : `RR-${cleaned}`;
    setRoomError(null);
    navigate(`/join/${encodeURIComponent(normalized)}`);
  }

  return (
    <MainLayout
      headerRight={
        <button
          type="button"
          onClick={() => navigate('/host')}
          className="rounded-xl bg-gradient-to-r from-purple-600 to-cyan-500 px-4 py-2 text-sm font-bold text-white shadow-lg shadow-purple-500/25 hover:brightness-110 transition"
        >
          Create Competition
        </button>
      }
    >
      <div className="space-y-10 py-2 sm:py-6">
        {/* Hero */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
          <div className="lg:col-span-7 space-y-5">
            <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-400/10 px-3.5 py-1 text-xs font-bold uppercase tracking-widest text-cyan-300">
              <Zap className="h-3.5 w-3.5" />
              Real-Time 40-Button Visual Search
            </div>
            <h1 className="font-display text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight text-white leading-[1.08]">
              Find the target.{' '}
              <span className="text-transparent bg-clip-text bg-gradient-to-r from-purple-400 via-fuchsia-400 to-cyan-300">
                Beat the clock.
              </span>{' '}
              Become the champion.
            </h1>
            <p className="text-base sm:text-lg text-slate-300 max-w-2xl leading-relaxed">
              Reaction Royale turns any room into a live esports arena. Hosts launch a room with an
              instant QR code, players scan to join on their phones, and everyone races simultaneously
              to locate the exact <strong className="text-white">colour + number</strong> tile out of 40 buttons.
            </p>

            <div className="flex flex-col sm:flex-row gap-3 pt-1">
              <button
                type="button"
                onClick={() => navigate('/host')}
                className="inline-flex items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-purple-600 via-fuchsia-600 to-cyan-500 px-6 py-3.5 text-base font-extrabold text-white shadow-xl shadow-purple-500/30 hover:brightness-110 transition"
              >
                Create Competition
                <ArrowRight className="h-5 w-5" />
              </button>

              <form onSubmit={handleJoinSubmit} className="flex flex-1 max-w-md gap-2">
                <input
                  type="text"
                  value={roomInput}
                  onChange={(e) => setRoomInput(e.target.value)}
                  placeholder="Room ID (e.g. RR-X7K29P)"
                  aria-label="Room ID"
                  className="flex-1 rounded-2xl bg-slate-900/90 border border-slate-700 px-4 py-3 text-sm font-mono uppercase text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
                />
                <button
                  type="submit"
                  className="rounded-2xl border border-cyan-400/50 bg-cyan-500/15 hover:bg-cyan-500/25 px-5 py-3 text-sm font-bold text-cyan-200 transition whitespace-nowrap"
                >
                  Join Room
                </button>
              </form>
            </div>
            {roomError && <p className="text-sm text-rose-400">{roomError}</p>}
          </div>

          {/* Visual Preview Card */}
          <div className="lg:col-span-5">
            <div className="neon-card rounded-3xl p-5 space-y-4">
              <div className="flex items-center justify-between text-xs font-bold uppercase tracking-widest text-cyan-300">
                <span>FIND THIS BUTTON!</span>
                <span className="rounded-md bg-blue-600 px-2.5 py-1 text-white font-mono">BLUE 42</span>
              </div>
              <div className="grid grid-cols-3 gap-2.5">
                {SAMPLE_TILES.map((tile) => (
                  <div
                    key={`${tile.label}-${tile.num}`}
                    className={`rounded-xl border border-white/25 py-3 text-center font-mono ${tile.bg} ${tile.text}`}
                  >
                    <div className="text-2xl font-black leading-none">{tile.num}</div>
                    <div className="text-[10px] font-sans font-bold uppercase mt-1 opacity-85">{tile.label}</div>
                  </div>
                ))}
              </div>
              <div className="flex items-center justify-between text-xs text-slate-400 pt-1">
                <span>Live rounds: 40 randomized tiles</span>
                <span className="text-amber-300 font-semibold">Up to +100 pts/round</span>
              </div>
            </div>
          </div>
        </section>

        {/* How to Play */}
        <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="neon-card rounded-2xl p-5 space-y-2">
            <div className="h-10 w-10 rounded-xl bg-purple-500/20 border border-purple-400/30 flex items-center justify-center text-purple-300">
              <QrCode className="h-5 w-5" />
            </div>
            <h2 className="font-display text-lg font-bold text-white">1. Scan & Join</h2>
            <p className="text-sm text-slate-300">
              Host creates a room and displays the live QR code. Players scan on mobile or desktop and enter a username—no signup required.
            </p>
          </div>
          <div className="neon-card rounded-2xl p-5 space-y-2">
            <div className="h-10 w-10 rounded-xl bg-cyan-500/20 border border-cyan-400/30 flex items-center justify-center text-cyan-300">
              <Crosshair className="h-5 w-5" />
            </div>
            <h2 className="font-display text-lg font-bold text-white">2. Match Colour & Number</h2>
            <p className="text-sm text-slate-300">
              Every player sees the exact same 40-button grid. Match <strong>both</strong> the target colour and number—you only get one tap per round!
            </p>
          </div>
          <div className="neon-card rounded-2xl p-5 space-y-2">
            <div className="h-10 w-10 rounded-xl bg-amber-500/20 border border-amber-400/30 flex items-center justify-center text-amber-300">
              <Trophy className="h-5 w-5" />
            </div>
            <h2 className="font-display text-lg font-bold text-white">3. Climb the Leaderboard</h2>
            <p className="text-sm text-slate-300">
              Faster valid taps earn up to 100 points. Wrong taps or false starts cost -25 points. Compete through automatic rounds until the match timer expires.
            </p>
          </div>
        </section>

        {/* Rules & Scoring */}
        <section className="neon-card rounded-2xl p-5 sm:p-6 grid grid-cols-1 md:grid-cols-2 gap-6">
          <div>
            <h3 className="font-display text-lg font-bold text-white flex items-center gap-2 mb-3">
              <ShieldCheck className="h-5 w-5 text-cyan-300" />
              Competition Rules
            </h3>
            <ul className="space-y-2 text-sm text-slate-300">
              <li>• Individual competition—every player competes on the global leaderboard.</li>
              <li>• The host chooses the match duration and can stop the match at any time.</li>
              <li>• Rounds start automatically; players see the top five until the final results.</li>
              <li>• One attempt per round; false starts before the go signal incur -25 pts.</li>
              <li>• Late joiners enter at 0 pts and become eligible from the next round.</li>
              <li>• Cumulative score never drops below 0.</li>
            </ul>
          </div>
          <div>
            <h3 className="font-display text-lg font-bold text-white flex items-center gap-2 mb-3">
              <Users className="h-5 w-5 text-purple-300" />
              Scoring Tiers
            </h3>
            <div className="grid grid-cols-2 gap-2 text-xs font-mono">
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 px-3 py-2 flex justify-between">
                <span className="text-slate-300">&lt; 150 ms</span>
                <span className="text-emerald-400 font-bold">+100</span>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 px-3 py-2 flex justify-between">
                <span className="text-slate-300">150–199 ms</span>
                <span className="text-emerald-400 font-bold">+90</span>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 px-3 py-2 flex justify-between">
                <span className="text-slate-300">200–249 ms</span>
                <span className="text-cyan-300 font-bold">+80</span>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 px-3 py-2 flex justify-between">
                <span className="text-slate-300">250–299 ms</span>
                <span className="text-cyan-300 font-bold">+70</span>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 px-3 py-2 flex justify-between">
                <span className="text-slate-300">300–399 ms</span>
                <span className="text-amber-300 font-bold">+50</span>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 px-3 py-2 flex justify-between">
                <span className="text-slate-300">400–499 ms</span>
                <span className="text-amber-300 font-bold">+30</span>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 px-3 py-2 flex justify-between">
                <span className="text-slate-300">500+ ms</span>
                <span className="text-slate-200 font-bold">+10</span>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 px-3 py-2 flex justify-between">
                <span className="text-rose-300">Wrong / FS</span>
                <span className="text-rose-400 font-bold">-25</span>
              </div>
            </div>
          </div>
        </section>
      </div>
    </MainLayout>
  );
}

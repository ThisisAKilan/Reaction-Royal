import { Download, X } from 'lucide-react';

interface QRModalProps {
  open: boolean;
  roomId: string;
  joiningUrl: string;
  qrUrl: string;
  onClose: () => void;
}

export function QRModal({ open, roomId, joiningUrl, qrUrl, onClose }: QRModalProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-4 backdrop-blur-sm">
      <div className="neon-card relative w-full max-w-lg rounded-3xl p-6 sm:p-8 text-center">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close full-screen QR"
          className="absolute right-4 top-4 rounded-xl border border-slate-700 p-2 text-slate-300 hover:bg-slate-800"
        >
          <X className="h-5 w-5" />
        </button>

        <div className="text-xs font-bold uppercase tracking-widest text-cyan-300">
          Scan to Join Competition
        </div>
        <div className="font-mono text-3xl sm:text-4xl font-extrabold text-white mt-1">
          {roomId}
        </div>

        <div className="my-6 inline-block rounded-2xl bg-white p-4 shadow-2xl">
          <img
            src={qrUrl}
            alt={`QR code for room ${roomId}`}
            className="h-64 w-64 sm:h-80 sm:w-80 object-contain"
          />
        </div>

        <div className="rounded-xl bg-slate-900/90 border border-slate-800 px-3 py-2 text-xs font-mono text-slate-300 break-all mb-4">
          {joiningUrl}
        </div>

        <a
          href={qrUrl}
          download={`reaction-royale-${roomId}.png`}
          className="inline-flex items-center gap-2 rounded-xl bg-purple-600 hover:bg-purple-500 px-5 py-2.5 text-sm font-semibold text-white"
        >
          <Download className="h-4 w-4" />
          Download QR PNG
        </a>
      </div>
    </div>
  );
}

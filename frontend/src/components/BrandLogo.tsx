import { Link } from 'react-router-dom';

interface BrandLogoProps {
  compact?: boolean;
  to?: string;
}

export function BrandLogo({ compact = false, to = '/' }: BrandLogoProps) {
  return (
    <Link
      to={to}
      aria-label="Zevra home"
      className="inline-flex items-center focus:outline-none"
    >
      <img
        src="/zevra-logo.jpeg"
        alt="Zevra - Where Intelligence Evolves"
        className={compact ? 'h-10 w-10 object-contain' : 'h-12 w-12 object-contain sm:h-14 sm:w-14'}
      />
    </Link>
  );
}

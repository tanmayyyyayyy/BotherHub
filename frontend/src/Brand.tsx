import logoMark from './assets/botherhub-logo.png';

export function BotherHubMark({ size = 36, className = '' }: { size?: number; className?: string }) {
  return (
    <img
      src={logoMark}
      width={size}
      height={size}
      alt="BotherHub logo"
      className={`botherhub-logo-img ${className}`.trim()}
      style={{ width: size, height: size, objectFit: 'contain', borderRadius: Math.round(size * 0.25), display: 'block' }}
    />
  );
}

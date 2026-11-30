export type BeamMood = 'watch' | 'alert' | 'investigating' | 'verified' | 'quiet';

export function BotherHubMark({ size = 36 }: { size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 64 64" role="img" aria-label="BotherHub lighthouse logo">
    <rect width="64" height="64" rx="18" fill="#D2042D" />
    <g className="logo-rays" fill="none" stroke="#B9D3EA" strokeLinecap="round" strokeWidth="2.5">
      <path d="M7 17 18 21M5 27h12M7 37l11-4M57 17l-11 4M59 27H47M57 37l-11-4" />
    </g>
    <path d="m23 17 9-10 9 10z" fill="#14213A" />
    <rect x="24" y="16" width="16" height="11" rx="3" fill="#B9D3EA" stroke="#14213A" strokeWidth="2" />
    <circle className="logo-light" cx="32" cy="21.5" r="3" fill="#fff" />
    <path d="m24 27 16 0 6 28H18z" fill="#fff" stroke="#14213A" strokeLinejoin="round" strokeWidth="2.5" />
    <path d="m23.4 30 17.2 0 1 4H22.5zM20.6 45h22.8l1 5H19.5z" fill="#D2042D" />
    <path d="M17 55h30v3a3 3 0 0 1-3 3H20a3 3 0 0 1-3-3z" fill="#14213A" />
  </svg>;
}

export function BeamMascot({ mood = 'watch', size = 100, className = '' }: { mood?: BeamMood; size?: number; className?: string }) {
  const alert = mood === 'alert';
  const quiet = mood === 'quiet';
  const investigating = mood === 'investigating';
  return <svg className={`beam-mascot beam-${mood} ${className}`} width={size} height={size * 1.08} viewBox="0 0 260 280" role="img" aria-label={`Beam the lighthouse guide, ${mood}`}>
    <rect x="3" y="3" width="254" height="274" rx="28" fill="#14213A" />
    <g fill="#B9D3EA" opacity=".65"><circle cx="34" cy="48" r="2"/><circle cx="218" cy="42" r="2.5"/><circle cx="45" cy="102" r="1.5"/><circle cx="220" cy="127" r="1.5"/><circle cx="194" cy="72" r="1.5"/></g>
    <g className="beam-rays" fill="none" stroke={alert ? '#D2042D' : '#B9D3EA'} strokeLinecap="round" strokeWidth={alert ? 5 : 3}>
      <path d="m38 103 31 8M30 126h35M39 149l30-9M222 103l-31 8M230 126h-35M221 149l-30-9" />
    </g>
    <circle className="beam-glow" cx="130" cy="109" r={alert ? 48 : 39} fill={alert ? '#D2042D' : '#B9D3EA'} opacity={quiet ? '.1' : '.2'} />
    <path d="M72 232h116v15a8 8 0 0 1-8 8H80a8 8 0 0 1-8-8z" fill="#0C172B" />
    <path d="m92 132 76 0 23 103H69z" fill="#fff" stroke="#0C172B" strokeLinejoin="round" strokeWidth="4" />
    <path d="m88 150 84 0 4 16H84zM76 201h108l4 16H72z" fill="#D2042D" />
    <path d="M83 126h94v9H83z" fill="#0C172B" />
    <path d="M92 89a38 38 0 0 1 76 0v37H92z" fill="#B9D3EA" stroke="#0C172B" strokeWidth="4" />
    <path d="M84 92a46 46 0 0 1 92 0z" fill="#D2042D" stroke="#0C172B" strokeLinejoin="round" strokeWidth="4" />
    <circle cx="130" cy="48" r="6" fill="#0C172B" />
    {!quiet ? <g className="beam-eyes" fill="#14213A"><circle cx="116" cy="106" r="5.5"/><circle cx="144" cy="106" r="5.5"/><circle cx="118" cy="104" r="1.7" fill="#fff"/><circle cx="146" cy="104" r="1.7" fill="#fff"/></g> : <g fill="none" stroke="#14213A" strokeLinecap="round" strokeWidth="3"><path d="M108 108q8 8 16 0M136 108q8 8 16 0"/></g>}
    {alert ? <ellipse cx="130" cy="119" rx="5" ry="7" fill="#14213A"/> : investigating ? <path d="M120 119h20" stroke="#14213A" strokeWidth="3" strokeLinecap="round"/> : <path d="M121 117q9 8 18 0" fill="none" stroke="#14213A" strokeWidth="3" strokeLinecap="round"/>}
    <circle cx="101" cy="119" r="5" fill="#D2042D" opacity=".2"/><circle cx="159" cy="119" r="5" fill="#D2042D" opacity=".2"/>
  </svg>;
}

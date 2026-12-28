export function HeroIllustration() {
  return (
    <svg
      className="hero-art"
      viewBox="0 0 520 440"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="Abstract illustration of a weekly class schedule being assembled"
    >
      <path
        d="M70 230C40 160 90 60 190 50C290 40 360 10 420 70C480 130 470 240 410 290C350 340 330 410 240 400C150 390 100 300 70 230Z"
        fill="#eee0c4"
      />

      <g transform="rotate(-4 260 220)">
        <rect x="95" y="95" width="300" height="250" rx="22" fill="#fffdf8" stroke="#1b1810" strokeWidth="2.5" />
        <rect x="95" y="95" width="300" height="52" rx="22" fill="#1b1810" />
        <circle cx="130" cy="121" r="7" fill="#e35b3f" />
        <circle cx="154" cy="121" r="7" fill="#e3a53f" />
        <circle cx="178" cy="121" r="7" fill="#52785f" />

        {/* grid */}
        <g stroke="#e6ddc8" strokeWidth="1.5">
          <line x1="155" y1="147" x2="155" y2="345" />
          <line x1="215" y1="147" x2="215" y2="345" />
          <line x1="275" y1="147" x2="275" y2="345" />
          <line x1="335" y1="147" x2="335" y2="345" />
          <line x1="95" y1="195" x2="395" y2="195" />
          <line x1="95" y1="243" x2="395" y2="243" />
          <line x1="95" y1="291" x2="395" y2="291" />
        </g>

        {/* scheduled blocks */}
        <rect x="100" y="152" width="50" height="38" rx="8" fill="#e35b3f" opacity="0.9" />
        <rect x="160" y="200" width="50" height="86" rx="8" fill="#3a6a85" opacity="0.9" />
        <rect x="220" y="152" width="50" height="38" rx="8" fill="#e3a53f" opacity="0.9" />
        <rect x="280" y="248" width="50" height="38" rx="8" fill="#52785f" opacity="0.9" />
        <rect x="340" y="152" width="50" height="86" rx="8" fill="#e3a53f" opacity="0.55" />
        <rect x="220" y="296" width="50" height="38" rx="8" fill="#e35b3f" opacity="0.55" />
      </g>

      {/* floating AI note card */}
      <g transform="rotate(6 420 90)">
        <rect x="358" y="40" width="130" height="78" rx="16" fill="#1b1810" />
        <circle cx="384" cy="68" r="6" fill="#f6f1e6" />
        <rect x="400" y="63" width="70" height="8" rx="4" fill="#f6f1e6" opacity="0.85" />
        <rect x="384" y="86" width="86" height="8" rx="4" fill="#f6f1e6" opacity="0.5" />
        <rect x="384" y="100" width="60" height="8" rx="4" fill="#f6f1e6" opacity="0.5" />
      </g>

      {/* small accents */}
      <circle cx="78" cy="340" r="10" fill="#e3a53f" />
      <circle cx="450" cy="330" r="7" fill="#3a6a85" />
      <path d="M40 150 Q55 135 70 150" stroke="#1b1810" strokeWidth="2.5" strokeLinecap="round" fill="none" />
    </svg>
  );
}

type IconProps = { color: string };

export function ChatIcon({ color }: IconProps) {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
      <path
        d="M4 5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-4 4v-4H6a2 2 0 0 1-2-2V5Z"
        stroke={color}
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <circle cx="9" cy="9.5" r="1.1" fill={color} />
      <circle cx="12" cy="9.5" r="1.1" fill={color} />
      <circle cx="15" cy="9.5" r="1.1" fill={color} />
    </svg>
  );
}

export function GridIcon({ color }: IconProps) {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
      <rect x="3.5" y="3.5" width="17" height="17" rx="3" stroke={color} strokeWidth="1.8" />
      <path d="M3.5 10h17M10 3.5v17" stroke={color} strokeWidth="1.8" />
      <rect x="12.5" y="12.5" width="4.5" height="4.5" rx="1" fill={color} />
    </svg>
  );
}

export function ShieldIcon({ color }: IconProps) {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
      <path
        d="M12 3.5 19.5 6.5V11.5C19.5 16.5 16.2 19.6 12 20.5C7.8 19.6 4.5 16.5 4.5 11.5V6.5L12 3.5Z"
        stroke={color}
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path d="M9 12l2.2 2.2L15.5 9.8" stroke={color} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function BoltIcon({ color }: IconProps) {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
      <path
        d="M13 3 6 13.5h5L10.5 21 18 10.2h-5.3L13 3Z"
        stroke={color}
        strokeWidth="1.8"
        strokeLinejoin="round"
        fill="none"
      />
    </svg>
  );
}

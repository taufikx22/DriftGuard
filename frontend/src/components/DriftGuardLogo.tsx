export function DriftGuardLogo({ size = 24 }: { size?: number }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 100 100"
      width={size}
      height={size}
      fill="none"
      role="img"
      aria-label="DriftGuard Logo"
      style={{ flexShrink: 0, display: "block" }}
    >
      <defs>
        <mask id="dg-pivot-cutout">
          <rect width="100" height="100" fill="white" />
          <circle cx="50" cy="50" r="10.2" fill="black" />
        </mask>
      </defs>
      <g mask="url(#dg-pivot-cutout)">
        <rect x="20" y="10" width="20" height="70" fill="#1D2125" />
        <rect x="60" y="20" width="20" height="70" fill="#1D2125" />
        <polygon points="20,20 30,20 80,64 80,80 70,80 20,36" fill="#2E5381" />
      </g>
      <circle cx="50" cy="50" r="5" fill="#FF4A4B" />
    </svg>
  );
}

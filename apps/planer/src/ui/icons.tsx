/**
 * Ikony interfejsu (SVG, obrys 1.6 px, kolor = currentColor).
 * Zastępują znaki Unicode/emoji, które w różnych systemach mają różny wygląd i rozmiar.
 */
const P: Record<string, React.ReactNode> = {
  select: <path d="M5 3.5l12.5 7.2-5.6 1.3-2.6 5.4z" fill="currentColor" stroke="none" />,
  pan: (
    <path d="M8 11V5.5a1.4 1.4 0 0 1 2.8 0V10m0-.5V4.2a1.4 1.4 0 0 1 2.8 0V10m0-4.3a1.4 1.4 0 0 1 2.8 0V12m-8.4-1L6 9.4a1.5 1.5 0 0 0-2.2 2l3 4.2A5.5 5.5 0 0 0 11.3 18h1.3a4 4 0 0 0 4-4v-2.3" />
  ),
  line: (
    <>
      <path d="M4.5 16.5L16 5" strokeDasharray="2.6 2.2" />
      <circle cx="4.5" cy="16.5" r="1.6" fill="currentColor" />
      <circle cx="16" cy="5" r="1.6" fill="currentColor" />
    </>
  ),
  route: (
    <>
      <path d="M3.5 16H9V7h7.5" />
      <circle cx="3.5" cy="16" r="1.6" fill="currentColor" />
      <circle cx="16.5" cy="7" r="1.6" fill="currentColor" />
    </>
  ),
  connection: (
    <>
      <circle cx="4.5" cy="14.5" r="2" />
      <circle cx="15.5" cy="5.5" r="2" />
      <path d="M6.3 13.3c3.2-.6 5.8-3.2 7.4-6.6" strokeDasharray="2.4 2" />
    </>
  ),
  text: <path d="M4.5 5.5V4h11v1.5M10 4v12m-2.5 0h5" />,
  measure: (
    <>
      <rect x="2.5" y="7" width="15" height="6" rx="1" />
      <path d="M5.5 7v2.5M8.5 7v3.5M11.5 7v2.5M14.5 7v3.5" />
    </>
  ),
  area: (
    <>
      <path d="M4 15.5L6.5 4.5h10l-2.5 11z" fill="currentColor" fillOpacity=".18" />
    </>
  ),
  room: (
    <>
      <path d="M3.5 4h13v12h-13zM3.5 11h6v5M12.5 4v4" />
    </>
  ),
  calibrate: (
    <>
      <path d="M3 10h14M5.5 7.5L3 10l2.5 2.5M14.5 7.5L17 10l-2.5 2.5M3 4.5v2M17 4.5v2M3 13.5v2M17 13.5v2" />
    </>
  ),
  undo: <path d="M7.5 5L4 8.5 7.5 12M4.5 8.5h7a4 4 0 0 1 0 8H9" />,
  redo: <path d="M12.5 5L16 8.5 12.5 12M15.5 8.5h-7a4 4 0 0 0 0 8H11" />,
  zoomIn: <path d="M10 4.5v11M4.5 10h11" />,
  zoomOut: <path d="M4.5 10h11" />,
  rotLeft: <path d="M4.5 4.5v4h4M5 8.2A6 6 0 1 1 4.6 12" />,
  rotRight: <path d="M15.5 4.5v4h-4M15 8.2A6 6 0 1 0 15.4 12" />,
  prev: <path d="M12.5 4.5L7 10l5.5 5.5" />,
  next: <path d="M7.5 4.5L13 10l-5.5 5.5" />,
  help: (
    <>
      <circle cx="10" cy="10" r="7" />
      <path d="M7.8 8a2.3 2.3 0 1 1 3.3 2c-.7.4-1.1.9-1.1 1.7v.4" />
      <circle cx="10" cy="14.3" r=".6" fill="currentColor" />
    </>
  ),
  eye: (
    <>
      <path d="M2 10s3-5.5 8-5.5S18 10 18 10s-3 5.5-8 5.5S2 10 2 10z" />
      <circle cx="10" cy="10" r="2.4" />
    </>
  ),
  eyeOff: <path d="M3 3l14 14M8.3 5A8 8 0 0 1 10 4.5c5 0 8 5.5 8 5.5a14 14 0 0 1-2.3 3M12 14.9a6 6 0 0 1-2 .6C5 15.5 2 10 2 10a14 14 0 0 1 3.4-4" />,
  lock: (
    <>
      <rect x="4.5" y="9" width="11" height="8" rx="1.5" />
      <path d="M7 9V6.5a3 3 0 0 1 6 0V9" />
    </>
  ),
  unlock: (
    <>
      <rect x="4.5" y="9" width="11" height="8" rx="1.5" />
      <path d="M7 9V6.5a3 3 0 0 1 5.8-1" />
    </>
  ),
  bolt: <path d="M11 2.5L4.5 11.5H10l-1 6 6.5-9H10z" fill="currentColor" stroke="none" />,
  sidebarLeft: <path d="M3.5 4.5h13v11h-13zM8 4.5v11" />,
  sidebarRight: <path d="M3.5 4.5h13v11h-13zM12 4.5v11" />,
  star: <path d="M10 2.8l2.2 4.6 5 .6-3.7 3.4 1 5-4.5-2.5-4.5 2.5 1-5L2.8 8l5-.6z" />,
  starFilled: <path d="M10 2.8l2.2 4.6 5 .6-3.7 3.4 1 5-4.5-2.5-4.5 2.5 1-5L2.8 8l5-.6z" fill="currentColor" />,
  close: <path d="M5.5 5.5l9 9M14.5 5.5l-9 9" />,
  upload: <path d="M10 13V4M6 7.5L10 3.5l4 4M4 13.5v2.5h12v-2.5" />,
}

export type IconName = keyof typeof P

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return (
    <svg className="ico" width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {P[name]}
    </svg>
  )
}

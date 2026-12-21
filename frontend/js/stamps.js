// Ink stamps as inline SVG. Static markup only (no user data), so innerHTML is safe here.
const FILTER = `
<filter id="ink-rough" x="-8%" y="-8%" width="116%" height="116%">
  <feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="2" seed="7" result="warp"/>
  <feDisplacementMap in="SourceGraphic" in2="warp" scale="3.2" result="wobble"/>
  <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="11" result="grain"/>
  <feColorMatrix in="grain" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.7 1.8" result="mask"/>
  <feComposite in="wobble" in2="mask" operator="in"/>
</filter>`;

function scallop(r, bumps, amp) {
  let d = "";
  for (let a = 0; a <= 360; a += 2) {
    const rad = (a * Math.PI) / 180;
    const rr = r + amp * Math.cos(bumps * rad);
    d += `${a === 0 ? "M" : "L"}${(100 + rr * Math.cos(rad)).toFixed(2)},${(100 + rr * Math.sin(rad)).toFixed(2)} `;
  }
  return d + "Z";
}

const KINDS = {
  verified: {
    cls: "", label: "Verified seal",
    svg: `<svg viewBox="0 0 200 200" role="img" aria-label="Verified seal"><defs>${FILTER}</defs>
      <g filter="url(#ink-rough)" fill="none" stroke="currentColor">
        <path d="${scallop(92, 30, 2.6)}" stroke-width="3"/>
        <circle cx="100" cy="100" r="79" stroke-width="2"/>
        <circle cx="100" cy="100" r="51" stroke-width="1.6"/>
        <path id="seal-ring" d="M100,100 m-65,0 a65,65 0 1,1 130,0 a65,65 0 1,1 -130,0" stroke="none"/>
        <text fill="currentColor" stroke="none" font-size="12.5" font-weight="700" font-family="Hanken Grotesk, system-ui, sans-serif">
          <textPath href="#seal-ring" textLength="392" lengthAdjust="spacing">VERIFIED ON THE REGISTRY</textPath></text>
        <path d="M76 102 L93 119 L126 80" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
      </g></svg>`,
  },
  tampered: {
    cls: "wide red", label: "Not in registry stamp",
    svg: `<svg viewBox="0 0 260 112" role="img" aria-label="Not in registry"><defs>${FILTER}</defs>
      <g filter="url(#ink-rough)" fill="none" stroke="currentColor">
        <rect x="6" y="6" width="248" height="100" rx="6" stroke-width="5"/>
        <rect x="16" y="16" width="228" height="80" rx="3" stroke-width="1.8"/>
        <g fill="currentColor" stroke="none" font-weight="800" font-family="Hanken Grotesk, system-ui, sans-serif" text-anchor="middle">
          <text x="130" y="53" font-size="29" textLength="150" lengthAdjust="spacing">NOT IN</text>
          <text x="130" y="85" font-size="29" textLength="190" lengthAdjust="spacing">REGISTRY</text></g>
      </g></svg>`,
  },
  revoked: {
    cls: "wide amber", label: "Revoked stamp",
    svg: `<svg viewBox="0 0 260 112" role="img" aria-label="Revoked"><defs>${FILTER}</defs>
      <g filter="url(#ink-rough)" fill="none" stroke="currentColor">
        <rect x="6" y="6" width="248" height="100" rx="6" stroke-width="5"/>
        <rect x="16" y="16" width="228" height="80" rx="3" stroke-width="1.8"/>
        <text x="130" y="71" fill="currentColor" stroke="none" font-size="38" font-weight="800" text-anchor="middle"
          font-family="Hanken Grotesk, system-ui, sans-serif" textLength="196" lengthAdjust="spacing">REVOKED</text>
      </g></svg>`,
  },
};

export function stamp(kind) {
  const k = KINDS[kind];
  const wrap = document.createElement("div");
  wrap.className = `stamp is-new ${k.cls}`.trim();
  wrap.innerHTML = k.svg;
  return wrap;
}

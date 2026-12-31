// The demo shop, drawn in chalk: sign, awning, shelves, scale, khata, UPI stand, cash box.
// Each thing belongs to one job, so the thing in use lights up in that job's colour as the day
// goes on (data-now), the bulb comes on in the evening (data-night), and the shutter goes up in
// the morning and down at night (Motion.tsx moves .shop-shutter). Without motion it's simply open.
const SLATS = Array.from({ length: 13 }, (_, i) => 98 + i * 14);
const SCALLOPS = Array.from({ length: 10 }, (_, i) => 14 + i * 39.2);

export function ShopScene({ id, name, className = "" }: { id: string; name: string; className?: string }) {
  const clip = `shop-open-${id}`;
  return (
    <svg className={`shop ${className}`} viewBox="0 0 420 296" aria-hidden="true" focusable="false">
      <defs><clipPath id={clip}><rect x="38" y="84" width="344" height="188" /></clipPath>
        <radialGradient id={`${clip}-glow`}><stop offset="0" stopColor="#ffe9a8" stopOpacity="0.55" /><stop offset="1" stopColor="#ffe9a8" stopOpacity="0" /></radialGradient></defs>
      <g clipPath={`url(#${clip})`}><circle className="so-glow" cx="210" cy="116" r="78" fill={`url(#${clip}-glow)`} /></g>
      <g className="shop-lines" filter="url(#chalk)">
        {/* bulb */}
        <g className="so-bulb"><path d="M210 84 V104" /><circle cx="210" cy="112" r="8" /></g>
        {/* shelves */}
        <path d="M50 146 H186 M234 146 H322 M50 190 H186 M234 190 H322" />
        <path d="M58 146 V126 Q58 122 62 122 H74 Q78 122 78 126 V146 M60 122 V117 H76 V122 M84 146 V126 Q84 122 88 122 H100 Q104 122 104 126 V146 M86 122 V117 H102 V122" />
        <path d="M56 190 V166 H76 V190 M82 190 V160 H98 V190 M104 190 V170 H124 V190 M130 190 V164 H146 V190 M152 190 V168 H178 V190 M242 190 V166 H262 V190 M268 190 V172 H292 V190 M298 190 V162 H314 V190" />
        <path d="M242 146 L246 120 H262 L266 146 M274 146 L278 122 H294 L298 146" />
        {/* stock: oil tins on the shelf, a sack by the counter */}
        <g className="so so-stock">
          <path d="M114 146 V118 H134 V146 Z M120 118 V113 H128 V118 M114 128 H134 M142 146 V118 H162 V146 Z M148 118 V113 H156 V118 M142 128 H162" />
          <path className="so-fill" d="M12 272 Q6 240 18 226 Q14 218 22 216 H44 Q52 218 47 226 Q60 240 54 272 Z M20 226 H46 M24 246 H42" />
        </g>
        {/* counter, and the weighing scale on it */}
        <path className="so-fill" d="M62 216 H382 V272 H62 Z" /><path d="M62 226 H382 M142 226 V272 M222 226 V272 M302 226 V272" />
        <path d="M84 216 H126 L120 206 H90 Z M105 206 V190 M78 190 H132 M78 190 Q78 183 88 183 H122 Q132 183 132 190" />
        {/* udhaar: the khata, open on the counter */}
        <g className="so so-udhaar"><path className="so-fill" d="M154 214 L160 196 Q174 191 184 198 Q194 191 208 196 L214 214 Q196 208 184 214 Q172 208 154 214 Z" /><path d="M184 198 V214 M165 201 L177 201 M191 201 L203 201 M163 207 L176 206 M192 206 L205 207" /></g>
        {/* UPI: the QR stand */}
        <g className="so so-upi"><path className="so-fill" d="M236 180 H268 V212 H236 Z" /><path d="M244 216 L248 212 H256 L260 216 M241 185 H249 V193 H241 Z M255 185 H263 V193 H255 Z M241 199 H249 V207 H241 Z M255 199 H258 M262 199 V203 M255 206 H259 M263 207 V207.5" /></g>
        {/* collections: the list on the wall */}
        <g className="so so-vasooli"><path className="so-fill" d="M336 108 H372 V160 H336 Z" /><path d="M354 103 V111 M343 120 H346 M351 120 H366 M343 131 H346 M351 131 H363 M343 142 H346 M351 142 H366 M343 152 H346 M351 152 H360" /></g>
        {/* galla: the cash box */}
        <g className="so so-galla"><path className="so-fill" d="M290 194 H346 V216 H290 Z" /><path d="M290 194 L298 184 H338 L346 194 M313 203 H323 V209 H313 Z" /></g>
      </g>
      <g clipPath={`url(#${clip})`}>
        <g className="shop-shutter">
          <rect x="38" y="84" width="344" height="188" />
          <path d={SLATS.map((y) => `M38 ${y} H382`).join(" ")} /><path className="shop-pull" d="M188 262 H232" />
        </g>
      </g>
      {/* the front of the shop: posts, awning, sign, step */}
      <g className="shop-lines" filter="url(#chalk)">
        <path d="M38 84 V272 M382 84 V272 M4 274 H416 M22 284 H398" />
        <path className="so-fill" d={`M22 56 L14 78 ${SCALLOPS.map((x) => `Q${x + 19.6} 100 ${x + 39.2} 78`).join(" ")} L398 56 Z`} />
        <path d={SCALLOPS.slice(1).map((x) => `M${22 + (x - 14) * (376 / 392)} 56 L${x} 78`).join(" ")} />
        <path className="so-fill" d="M34 12 H386 V54 H34 Z" />
      </g>
      <text className="shop-sign" x="210" y="42" textAnchor="middle">{name}</text>
    </svg>
  );
}

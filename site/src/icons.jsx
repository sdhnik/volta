// Іконки з макетів Volta (stroke SVG, 24×24)
const S = ({ size = 18, color = '#FFFFFF', width = 2, children, fill = 'none' }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill={fill} stroke={color} stroke-width={width}
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{children}</svg>
);

export const Sun = (p) => (
  <S width={2.2} {...p}><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></S>
);
export const Moon = (p) => <S width={2.2} {...p}><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" /></S>;
export const Check = (p) => <S width={3} {...p}><path d="M20 6 9 17l-5-5" /></S>;
export const Chevron = (p) => <S width={2.4} {...p}><path d="M9 6l6 6-6 6" /></S>;
export const Back = (p) => <S {...p}><path d="M19 12H5M11 6l-6 6 6 6" /></S>;
export const ListIcon = (p) => <S {...p}><path d="M4 7h16M4 12h16M4 17h10" /></S>;
export const Flag = (p) => <S {...p}><path d="M5 21V4h11l-2 4 2 4H5" /></S>;
export const Down = (p) => <S {...p}><path d="M12 5v14M6 13l6 6 6-6" /></S>;
export const Speaker = (p) => <S {...p}><path d="M11 5 6 9H3v6h3l5 4zM15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13" /></S>;
export const Bulb = (p) => <S {...p}><path d="M12 3a6 6 0 0 0-3 11.2V17h6v-2.8A6 6 0 0 0 12 3zM10 21h4" /></S>;
export const CheckList = (p) => <S {...p}><path d="M9 6h11M9 12h11M9 18h11" /><path d="M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2" /></S>;
export const Lock = (p) => <S {...p}><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></S>;
export const Clock = (p) => <S {...p}><circle cx="12" cy="12" r="8" /><path d="M12 8v4l3 2" /></S>;
export const Walk = (p) => <S {...p}><circle cx="6" cy="18" r="2" /><circle cx="18" cy="6" r="2" /><path d="M8 18h7a3 3 0 0 0 0-6H9a3 3 0 0 1 0-6h7" /></S>;
export const Search = (p) => <S {...p}><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></S>;
export const Home = (p) => <S {...p}><path d="M4 10.5 12 4l8 6.5V20h-5v-6H9v6H4z" /></S>;
export const Bars = (p) => <S {...p}><path d="M5 20V12M12 20V5M19 20v-9" /></S>;
export const MapIcon = (p) => <S {...p}><path d="M4 6l5-2 6 2 5-2v14l-5 2-6-2-5 2z" /><path d="M9 4v14M15 6v14" /></S>;

export const Play = ({ size = 16, color = '#111111' }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5v14l12-7z" fill={color} /></svg>
);
export const Pause = ({ size = 26, color = '#FFFFFF' }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
    <rect x="6" y="5" width="4" height="14" rx="1.5" fill={color} /><rect x="14" y="5" width="4" height="14" rx="1.5" fill={color} />
  </svg>
);
export const NextIcon = () => (
  <S size={18}><path d="M6 5l9 7-9 7z" fill="#FFFFFF" /><path d="M19 5v14" /></S>
);

// Типи частин
export const Headphones = (p) => (
  <S {...p}><path d="M4 15v-3a8 8 0 0 1 16 0v3" /><rect x="3" y="14" width="5" height="7" rx="2" /><rect x="16" y="14" width="5" height="7" rx="2" /></S>
);
export const Book = (p) => <S {...p}><path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z" /><path d="M4 19V5M9 7h6" /></S>;
export const Chat = (p) => <S {...p}><path d="M4 5h16v11H9l-5 4z" /><path d="M8 10h8" /></S>;
export const Repeat = (p) => <S {...p}><path d="M4 11V9a3 3 0 0 1 3-3h12l-3-3M20 13v2a3 3 0 0 1-3 3H5l3 3" /></S>;
export const Mic = (p) => <S {...p}><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></S>;
export const Plus = (p) => <S {...p}><path d="M12 5v14M5 12h14" /></S>;

export const Film = (p) => <S {...p}><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M8 5v14M16 5v14M3 10h5M3 14h5M16 10h5M16 14h5" /></S>;

export const typeIcon = (part) => {
  if (part.bonus) return Plus;
  return { lt: Headphones, words: Book, dialogue: Chat, review: Repeat, questions: Mic, exam: Flag, story: Film, podcast: Headphones, media: Headphones, explain: Bulb }[part.type] || Headphones;
};

export const Logo = ({ size = 30 }) => (
  <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <path d="M6 8c2 0 3 1 4 3l6 13 6-13c1-2 2-3 4-3" stroke="#111111" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round" />
    <circle cx="26" cy="8" r="3.2" fill="#FFFFFF" />
  </svg>
);

// Зірочка-частина: пройдена зафарбована, поточна з товстим контуром
export const Star = ({ state }) => (
  <svg width="28" height="28" viewBox="-2 -2 44 44" aria-hidden="true">
    <path d="M20 0C21.3 12 26 18.7 40 20C26 21.3 21.3 28 20 40C18.7 28 14 21.3 0 20C14 18.7 18.7 12 20 0Z"
      fill={state === 'done' ? '#111111' : 'none'} stroke="#111111" stroke-width={state === 'current' ? 5 : 3} stroke-linejoin="round" />
  </svg>
);

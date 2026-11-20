// Facts from the station's map, for the AI. Gemini Nano has no map of its own: asked where something is, it
// guesses (it once named a city on another continent from GPS numbers). So before a "where…" question reaches
// Nano, the station looks the answer up in its own map, with plain code, and hands Nano the facts: the nearest
// places, how far, which way. Nano only puts them into words, in the person's language.

const RAD = Math.PI / 180;
const metres = (a, b) => { const x = (b.lon - a.lon) * RAD * Math.cos((a.lat + b.lat) / 2 * RAD), y = (b.lat - a.lat) * RAD; return Math.hypot(x, y) * 6371000; };
const heading = (a, b) => { const y = Math.sin((b.lon - a.lon) * RAD) * Math.cos(b.lat * RAD),
  x = Math.cos(a.lat * RAD) * Math.sin(b.lat * RAD) - Math.sin(a.lat * RAD) * Math.cos(b.lat * RAD) * Math.cos((b.lon - a.lon) * RAD);
  return (Math.atan2(y, x) / RAD + 360) % 360; };
const DIRS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"];

function inside(p, pts) {
  let inn = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [yi, xi] = pts[i], [yj, xj] = pts[j];
    if ((yi > p.lat) !== (yj > p.lat) && p.lon < (xj - xi) * (p.lat - yi) / (yj - yi) + xi) inn = !inn;
  }
  return inn;
}

// What people ask for, in a few of the languages travellers use most. A match picks the map category.
const ASKS = [
  ["toilets", /toilet|restroom|bathroom|washroom|\bwc\b|\bloo\b|toilettes|baño|banheiro|厕所|洗手间|卫生间|حمام|مرحاض|शौचालय/i, "toilets"],
  ["prayer", /pray|prayer|mosque|chapel|church|worship|quiet room|prière|mezquita|祈祷|礼拜|صلاة|مصلى|مسجد|प्रार्थना/i, "prayer rooms"],
  ["pharmacy", /pharmac|medicine|chemist|drug|clinic|doctor|medical|first aid|pharmacie|médecin|farmacia|药店|药房|医生|صيدلية|دواء|طبيب|दवा/i, "pharmacies and medical help"],
  ["money", /money|atm|cash|exchange|currency|bank|argent|change|dinero|cambio|换钱|取款|银行|صراف|صرافة|نقود|पैसे/i, "money exchange and ATMs"],
  ["info", /information|info desk|help desk|renseignement|información|问讯|咨询|استعلامات/i, "information desks"],
  ["water", /water|thirsty|\beau\b|agua|水|ماء/i, "drinking water"],
  ["food", /food|eat|restaurant|caf[eé]|coffee|hungry|manger|comida|吃|餐厅|咖啡|طعام|مطعم|أكل/i, "food and drink"],
  ["transport", /exit|way out|bus|taxi|metro|train|transport|parking|leave the airport|outside|sortie|salida|出口|出租车|巴士|مخرج|تاكسي|حافلة/i, "exits and transport"],
  ["lounge", /lounge|salon/i, "lounges"],
  ["hotel", /hotel|sleep|hôtel|酒店|فندق/i, "hotels"],
  ["smoking", /smok|fumer|吸烟|تدخين/i, "smoking areas"],
];

/** The map facts for `question`, or "" when it isn't about finding a place here. */
export function mapFacts(map, question) {
  if (!map?.places || !question || question.startsWith("[[")) return "";
  const here = map.here, area = (p) => map.outlines?.find((o) => o.kind === "terminal" && o.name && inside(p, o.pts))?.name;
  const say = (p, label) => {
    const d = metres(here, p), m = d < 1000 ? `${Math.max(10, Math.round(d / 10) * 10)} m` : `${(d / 1000).toFixed(1)} km`;
    const where = [p.level ? `level ${p.level}` : "", area(p) || "", p.hours ? `open ${p.hours}` : ""].filter(Boolean).join(", ");
    return `- ${label}: ${m} ${DIRS[Math.round(heading(here, p) / 45) % 8]} of the station (about ${Math.max(1, Math.round(d / 75))} min walk)${where ? `, ${where}` : ""}`;
  };
  const lines = [];
  for (const g of question.matchAll(/(?:gate|porte|puerta|登机口|بوابة)?\s*\b([A-E])\s?(\d{1,2})\b/gi)) {
    const ref = `${g[1].toUpperCase()}${g[2]}`;
    const p = map.places.find((x) => x.cat === "gate" && x.name.replace(/\s/g, "").toUpperCase().endsWith(ref));
    lines.push(p ? say(p, `Gate ${ref}`) : `- Gate ${ref}: not on this station's map`);
  }
  for (const [cat, re, title] of ASKS) {
    if (!re.test(question) || lines.length > 6) continue;
    const near = map.places.filter((p) => p.cat === cat).sort((a, b) => metres(here, a) - metres(here, b)).slice(0, 3);
    if (near.length) lines.push(`Nearest ${title}:`, ...near.map((p) => say(p, p.name || title)));
  }
  const asksWhere = /where|nearest|closest|find|how (do|can) i get|où|dónde|哪|أين|कहाँ/i.test(question);
  if (!lines.length && !asksWhere) return "";
  return `\n\nFacts from this station's map (${map.name}). The person is at the PHANTOM station: ${here.label || "here"}, ` +
    `within about 50 m. Directions are compass directions from the station.\n${lines.join("\n") || "- No matching place on the map."}\n` +
    `Answer with these facts only. Never invent other places, distances or directions. If the map doesn't have it, say so and suggest asking airport staff.`;
}

// Search launcher (ADR 0018): ready-made searches for a subject that open in the analyst's own browser. The app
// itself never visits these sites. Sites without a search URL open their home page and the search term is copied
// to the clipboard. People-search / data-broker sites are left out on purpose (terms of use, legal exposure).

export interface Launch { label: string; url: string; copy?: string; note?: string }
export interface LaunchGroup { title: string; items: Launch[] }

const e = encodeURIComponent;
const q = (s: string) => `"${s}"`;
const google = (query: string) => `https://www.google.com/search?q=${e(query)}`;
const g = (label: string, query: string, note?: string): Launch => ({ label, url: google(query), note });

function person(name: string, context: string[]): LaunchGroup[] {
  return [
    { title: "Search engines", items: [
      g("Google: exact name", q(name)), { label: "Bing: exact name", url: `https://www.bing.com/search?q=${e(q(name))}` },
      { label: "DuckDuckGo: exact name", url: `https://duckduckgo.com/?q=${e(q(name))}` },
      ...context.slice(0, 6).map((c) => g(`Google: name + ${c}`, `${q(name)} ${q(c)}`)),
      { label: "Google Images", url: `https://www.google.com/search?tbm=isch&q=${e(q(name))}` },
      g("Documents (PDF, Word, Excel)", `${q(name)} (filetype:pdf OR filetype:doc OR filetype:docx OR filetype:xlsx)`)] },
    { title: "Social networks (via Google)", items: [
      g("LinkedIn profiles", `site:linkedin.com/in ${q(name)}`), g("Facebook", `site:facebook.com ${q(name)}`),
      g("Instagram", `site:instagram.com ${q(name)}`), g("X / Twitter", `(site:x.com OR site:twitter.com) ${q(name)}`),
      g("TikTok", `site:tiktok.com ${q(name)}`), g("YouTube", `site:youtube.com ${q(name)}`), g("Reddit", `site:reddit.com ${q(name)}`)] },
    { title: "News, records & due diligence", items: [
      { label: "Google News", url: `https://news.google.com/search?q=${e(q(name))}` },
      g("Obituaries (relatives)", `${q(name)} (obituary OR "survived by" OR "predeceased")`),
      g("Wedding / engagement announcements", `${q(name)} (wedding OR engagement OR married)`),
      { label: "CourtListener (US court opinions & dockets)", url: `https://www.courtlistener.com/?q=${e(q(name))}` },
      { label: "OpenCorporates: officer / director roles", url: `https://opencorporates.com/officers?q=${e(name)}` },
      { label: "OpenSanctions: sanctions & PEP lists", url: `https://www.opensanctions.org/search/?q=${e(name)}` },
      g("Property, licences, voter (county / state sites)", `${q(name)} (property OR "parcel" OR licence OR license)`, "Most records are on county or state sites; this finds them.")] },
  ];
}

function username(u: string): LaunchGroup[] {
  return [
    { title: "Profiles (open directly)", items: [
      { label: "GitHub", url: `https://github.com/${e(u)}` }, { label: "GitLab", url: `https://gitlab.com/${e(u)}` },
      { label: "Reddit", url: `https://www.reddit.com/user/${e(u)}` }, { label: "X / Twitter", url: `https://x.com/${e(u)}` },
      { label: "Instagram", url: `https://www.instagram.com/${e(u)}/` }, { label: "TikTok", url: `https://www.tiktok.com/@${e(u)}` },
      { label: "Keybase", url: `https://keybase.io/${e(u)}` }, { label: "Medium", url: `https://medium.com/@${e(u)}` }] },
    { title: "Search engines", items: [
      g("Google: exact handle", q(u)), g("Pastes & forums", `${q(u)} (site:pastebin.com OR site:reddit.com OR site:stackoverflow.com)`),
      g("Handle in profile URLs", `inurl:${u}`)] },
  ];
}

function email(addr: string): LaunchGroup[] {
  const local = addr.split("@")[0];
  return [{ title: "Email", items: [
    g("Google: exact address", q(addr)), { label: "Bing: exact address", url: `https://www.bing.com/search?q=${e(q(addr))}` },
    { label: "Have I Been Pwned (breaches)", url: `https://haveibeenpwned.com/account/${e(addr)}` },
    g("Pastes", `${q(addr)} (site:pastebin.com OR site:ghostbin.site OR site:rentry.co)`),
    g("Local part as a handle", q(local), "Run maigret/sherlock on it too")] }];
}

function phone(p: string): LaunchGroup[] {
  const digits = p.replace(/[^\d+]/g, "");
  const national = digits.replace(/^\+1/, "");
  const us = national.length === 10 ? `${national.slice(0, 3)}-${national.slice(3, 6)}-${national.slice(6)}` : "";
  return [{ title: "Phone", items: [
    g("Google: as written", q(p)), g("Google: digits only", q(digits)),
    ...(us ? [g("Google: 555-555-5555 style", q(us)), g("Google: (555) 555-5555 style", q(`(${national.slice(0, 3)}) ${national.slice(3, 6)}-${national.slice(6)}`))] : []),
    { label: "WhatsApp chat link (shows if it is on WhatsApp)", url: `https://wa.me/${e(digits.replace("+", ""))}`, note: "Opening it does not message anyone" }] }];
}

function org(name: string, domain?: string): LaunchGroup[] {
  return [
    { title: "Company records", items: [
      { label: "OpenCorporates: companies", url: `https://opencorporates.com/companies?q=${e(name)}` },
      { label: "SEC EDGAR filings (US)", url: `https://www.sec.gov/cgi-bin/browse-edgar?company=${e(name)}&action=getcompany` },
      { label: "OpenSanctions", url: `https://www.opensanctions.org/search/?q=${e(name)}` },
      { label: "Google News", url: `https://news.google.com/search?q=${e(q(name))}` },
      g("Employees on LinkedIn", `site:linkedin.com/in ${q(name)}`),
      g("Breach / ransomware news", `${q(name)} (ransomware OR breach OR "data leak" OR extortion)`)] },
    ...(domain ? [{ title: "Domain", items: [
      { label: "crt.sh certificates", url: `https://crt.sh/?q=${e(domain)}` },
      { label: "Wayback Machine", url: `https://web.archive.org/web/*/${e(domain)}*` },
      g("Documents on the site", `site:${domain} (filetype:pdf OR filetype:docx OR filetype:xlsx)`)] }] : []),
    { title: "Ransomware & leak trackers", items: TRACKERS.map((t) => ({ label: t.name, url: t.url, copy: name, note: t.note })) },
  ];
}

function image(url: string): LaunchGroup[] {
  return [{ title: "Reverse image search", items: [
    { label: "Google Lens", url: `https://lens.google.com/uploadbyurl?url=${e(url)}` },
    { label: "Bing Visual Search", url: `https://www.bing.com/images/search?view=detailv2&iss=sbi&q=imgurl:${e(url)}` },
    { label: "Yandex Images (best for faces)", url: `https://yandex.com/images/search?rpt=imageview&url=${e(url)}` },
    { label: "TinEye", url: `https://tineye.com/search?url=${e(url)}` }] }];
}

function place(p: string): LaunchGroup[] {
  return [{ title: "Place", items: [
    { label: "Google Maps", url: `https://www.google.com/maps/search/${e(p)}` },
    { label: "OpenStreetMap", url: `https://www.openstreetmap.org/search?query=${e(p)}` },
    g("Google: exact address", q(p))] }];
}

/** Searches for one entity. `context` = names of places / employers already linked to it (person searches). */
export function launchers(type: string, value: string, context: string[] = []): LaunchGroup[] {
  if (type === "person") return person(value, context);
  if (type === "username" || type === "alias") return username(value.replace(/^@/, ""));
  if (type === "email") return email(value);
  if (type === "phone") return phone(value);
  if (type === "company") return org(value);
  if (type === "domain") return org(value.split(".")[0], value);
  if (type === "location" || type === "address") return place(value);
  if (type === "photo" || ((type === "url" || type === "account") && /\.(jpe?g|png|webp|gif)(\?|$)/i.test(value))) return image(value);
  return [{ title: "Search engines", items: [g("Google: exact", q(value)), { label: "Bing", url: `https://www.bing.com/search?q=${e(q(value))}` }] }];
}

/** Public ransomware / extortion trackers (victim and group tracking only; no leak sites). Checked 2026-12-20. */
export const TRACKERS: { name: string; url: string; note?: string }[] = [
  { name: "Ransomware.live", url: "https://www.ransomware.live", note: "Also searched automatically by Breach & ransomware intel" },
  { name: "RansomLook", url: "https://www.ransomlook.io", note: "Also searched automatically by Breach & ransomware intel" },
  { name: "Breach House", url: "https://breach.house" },
  { name: "CYBERCRIME.works", url: "https://cybercrime.works" },
  { name: "CTI.FYI", url: "https://cti.fyi" },
  { name: "eCrime.ch", url: "https://ecrime.ch" },
  { name: "Halcyon Attacks Lookout", url: "https://www.halcyon.ai/attacks" },
  { name: "Ransomfeed", url: "https://www.ransomfeed.it" },
  { name: "Dragons Eye", url: "https://dragonseye.io" },
  { name: "SOCRadar Ransomware Intelligence", url: "https://socradar.io/free-tools/ransomware-intelligence" },
  { name: "WatchGuard Ransomware Tracker", url: "https://www.watchguard.com/wgrd-security-hub/ransomware-tracker", note: "Beta" },
  { name: "DarkFeed", url: "https://darkfeed.io", note: "Not verified recently" },
  { name: "Dexpose", url: "https://dexpose.io", note: "Not verified recently" },
  { name: "BreachSense", url: "https://breachsense.com", note: "Likely paid" },
  { name: "RansomChats (negotiation archive)", url: "https://ransomch.at", note: "Last seen Sept 2026" },
  { name: "Ransomwhere (payment addresses)", url: "https://ransomwhe.re", note: "Search by group, not victim" },
];

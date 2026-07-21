# JobFight — Frontend

A modern, dark, space-themed landing site for JobFight, built with **Vite + React +
TypeScript + Tailwind CSS + Framer Motion**. Fully responsive.

## Run it

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Build for production:

```bash
npm run build      # outputs to frontend/dist
npm run preview    # preview the production build
```

Deploy `dist/` to Vercel, Netlify, Cloudflare Pages, or any static host.

## Sections
- **Hero** — the problem we solve + a live "inbox digest" preview card
- **Pipeline** — floating dual-marquee of the 26 sources we scrape
- **How it works** — 3-step explainer
- **Stories** — testimonials + live stats
- **Early access** — email + searchable role multiselect + location → Google Sheet
- **FAQ** — accordion

## Wiring the early-access form to Google Sheets (2 min)
The form already validates and shows success in **demo mode** (logs to console).
To capture real leads into the sheet:

1. Open the leads sheet:
   `https://docs.google.com/spreadsheets/d/1J2jiSgNv2FN7L01x-FQ7deN14XuzklCm1PIgEYyQE7c`
2. **Extensions → Apps Script**, paste `apps-script/Code.gs`, save.
3. **Deploy → New deployment → Web app** · Execute as **Me** · Access **Anyone** · Deploy.
4. Copy the `…/exec` URL into `src/config.ts` → `LEADS_ENDPOINT`.

Done — every submission appends a row: `Timestamp | Email | Roles | Location | Source`.

## Design
- **Palette:** deep-space `#070A12`, panels `#111726`, coral `#FF5A3C` (brand),
  mint `#4ADE80`, azure, gold — with an Earth-atmosphere glow arc.
- **Type:** JetBrains Mono throughout (terminal/tech aesthetic).
- **Motion:** Framer Motion reveals, dual marquee, floating cards, aurora blobs.
- Respects `prefers-reduced-motion`.

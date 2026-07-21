import { motion } from 'framer-motion'
import { PORTALS_ROW_A, PORTALS_ROW_B, SOURCE_COUNT, COMPANY_PAGES } from '../data'

const dot = ['#FF5A3C', '#5AA0F2', '#4ADE80', '#A78BFA', '#F6C445']

function Chip({ name, i }: { name: string; i: number }) {
  return (
    <div className="mx-2 flex shrink-0 items-center gap-2.5 rounded-2xl border border-white/10 bg-white/[0.04] px-5 py-3 shadow-ring backdrop-blur">
      <span className="grid h-7 w-7 place-items-center rounded-lg text-[12px] font-bold"
        style={{ backgroundColor: dot[i % dot.length] + '22', color: dot[i % dot.length] }}>
        {name[0]}
      </span>
      <span className="whitespace-nowrap text-[14px] font-medium text-white/90">{name}</span>
    </div>
  )
}

function Row({ items, dir }: { items: string[]; dir: 'l' | 'r' }) {
  const doubled = [...items, ...items]
  return (
    <div className="edge-fade flex overflow-hidden py-1.5">
      <div className={`marquee-track flex ${dir === 'l' ? 'animate-marquee' : 'animate-marqueeRev'}`}>
        {doubled.map((n, i) => <Chip key={`${n}-${i}`} name={n} i={i} />)}
      </div>
    </div>
  )
}

export default function Pipeline() {
  return (
    <section id="sources" className="relative border-y border-white/5 bg-space2/40 py-16">
      <div className="container-x mb-8 text-center">
        <motion.span initial={{ opacity: 0 }} whileInView={{ opacity: 1 }} viewport={{ once: true }} className="eyebrow">
          One pipeline, every source
        </motion.span>
        <motion.h2 initial={{ opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.6 }}
          className="mt-3 text-[clamp(1.6rem,4vw,2.6rem)] font-extrabold tracking-tight">
          We scrape <span className="text-coral">{SOURCE_COUNT} job boards</span> so you don't have to
        </motion.h2>
        <p className="mx-auto mt-3 max-w-xl text-[14px] text-ash">
          Plus <span className="text-white">{COMPANY_PAGES}</span> company career pages — all swept, de-duplicated and filtered every single day.
        </p>
      </div>

      <div className="space-y-1">
        <Row items={PORTALS_ROW_A} dir="l" />
        <Row items={PORTALS_ROW_B} dir="r" />
      </div>
    </section>
  )
}

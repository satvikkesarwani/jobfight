import { motion } from 'framer-motion'
import { Quote, Mail } from 'lucide-react'
import { TESTIMONIALS } from '../data'

const stats = [
  { v: '2,158', l: 'live roles daily' },
  { v: '26', l: 'job boards scanned' },
  { v: '2,700+', l: 'company career pages' },
  { v: '<24h', l: 'from posting to inbox' },
]

export default function Testimonials() {
  return (
    <section id="stories" className="space-bg relative border-t border-white/5 py-24">
      <div className="pointer-events-none absolute left-1/2 top-0 h-72 w-72 -translate-x-1/2 rounded-full bg-coral/10 blur-[120px]" />
      <div className="container-x relative">
        <div className="mx-auto mb-12 max-w-2xl text-center">
          <span className="eyebrow">Real inboxes, real matches</span>
          <h2 className="mt-3 text-[clamp(1.8rem,4.5vw,3rem)] font-extrabold tracking-tight">
            Early users already get <span className="text-coral">personalised</span> job emails
          </h2>
          <p className="mt-4 text-[15px] text-ash">Every morning, matched to their exact role and location — here's what they say.</p>
        </div>

        {/* stat strip */}
        <div className="mb-12 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {stats.map((s, i) => (
            <motion.div key={s.l} initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ delay: i * 0.08 }}
              className="glass p-5 text-center">
              <div className="text-2xl font-extrabold text-white sm:text-3xl">{s.v}</div>
              <div className="mt-1 text-[11px] uppercase tracking-widest text-ash">{s.l}</div>
            </motion.div>
          ))}
        </div>

        {/* testimonial cards */}
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {TESTIMONIALS.map((t, i) => (
            <motion.figure
              key={t.name}
              initial={{ opacity: 0, y: 28 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: (i % 3) * 0.1, duration: 0.6 }}
              className="glass flex flex-col p-6"
            >
              <Quote className="h-6 w-6" style={{ color: t.color }} />
              <blockquote className="mt-3 flex-1 text-[14px] leading-relaxed text-white/85">"{t.quote}"</blockquote>
              <figcaption className="mt-5 flex items-center gap-3 border-t border-white/10 pt-4">
                <span className="grid h-11 w-11 place-items-center rounded-full text-sm font-bold" style={{ backgroundColor: t.color + '22', color: t.color }}>
                  {t.initial}
                </span>
                <div>
                  <div className="text-[13.5px] font-semibold text-white">{t.name}</div>
                  <div className="text-[12px] text-ash">{t.role}</div>
                </div>
                <span className="ml-auto grid h-8 w-8 place-items-center rounded-lg bg-white/[0.05] text-mint"><Mail className="h-4 w-4" /></span>
              </figcaption>
            </motion.figure>
          ))}
        </div>
      </div>
    </section>
  )
}

import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Plus } from 'lucide-react'

const faqs = [
  { q: 'What exactly is JobFight?', a: 'JobFight scans 26 job boards and 2,700+ company career pages every day, keeps only genuine fresher & internship roles, de-duplicates them, and emails you the best new matches for your role and location — with direct apply links.' },
  { q: 'Is it really free?', a: 'Yes. Early access is completely free. Tell us your preferred roles and location once, and the daily digest lands in your inbox. No spam, one-click unsubscribe.' },
  { q: 'Which sources do you cover?', a: 'Internshala, Unstop, LinkedIn, Instahyre, Cutshort, Apna, RemoteOK, Working Nomads, The Hub, Himalayas, Arbeitnow and more — plus company career pages on Greenhouse, Lever, Ashby, Workday, SmartRecruiters and others.' },
  { q: 'How is it personalised?', a: "You choose your roles (e.g. Data Analyst, AI/ML Engineer, SDE) and location (a city or remote). We match and rank openings against exactly that, and only send roles you're eligible for as a fresher." },
  { q: 'How fresh are the postings?', a: 'We sweep daily and filter aggressively — no stale listings and no roles quietly demanding 3+ years. Most roles reach your inbox within 24 hours of being posted.' },
]

export default function FAQ() {
  const [open, setOpen] = useState<number | null>(0)
  return (
    <section id="faq" className="space-bg relative border-t border-white/5 py-24">
      <div className="container-x max-w-3xl">
        <div className="mb-12 text-center">
          <span className="eyebrow">Got questions?</span>
          <h2 className="mt-3 text-[clamp(1.8rem,4.5vw,3rem)] font-extrabold tracking-tight">Frequently asked</h2>
        </div>
        <div className="space-y-3">
          {faqs.map((f, i) => (
            <div key={f.q} className="glass overflow-hidden">
              <button onClick={() => setOpen(open === i ? null : i)} className="flex w-full items-center gap-4 px-6 py-5 text-left">
                <span className="text-[13px] font-bold text-coral/70">{String(i + 1).padStart(2, '0')}</span>
                <span className="flex-1 text-[15px] font-semibold text-white">{f.q}</span>
                <Plus className={`h-5 w-5 shrink-0 text-ash transition-transform duration-300 ${open === i ? 'rotate-45 text-coral' : ''}`} />
              </button>
              <AnimatePresence initial={false}>
                {open === i && (
                  <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.3 }}>
                    <p className="px-6 pb-6 pl-[3.4rem] text-[14px] leading-relaxed text-ash">{f.a}</p>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

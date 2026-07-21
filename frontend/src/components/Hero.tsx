import { motion } from 'framer-motion'
import { ArrowRight, MailCheck, MapPin, Sparkles, BadgeCheck } from 'lucide-react'

const rise = {
  hidden: { opacity: 0, y: 26 },
  show: (i: number) => ({ opacity: 1, y: 0, transition: { delay: 0.15 + i * 0.09, duration: 0.7, ease: [0.22, 1, 0.36, 1] } }),
}

const sampleJobs = [
  { role: 'Data Analyst Intern', co: 'Anaxee', loc: 'Remote', tag: 'New', color: '#4ADE80' },
  { role: 'Business Analyst', co: 'Sustainify', loc: 'Bengaluru', tag: 'Fresh', color: '#5AA0F2' },
  { role: 'AI/ML Engineer Intern', co: 'HARMAN', loc: 'Hyderabad', tag: 'New', color: '#FF5A3C' },
]

export default function Hero() {
  return (
    <section id="top" className="stars space-bg relative overflow-hidden pt-28 sm:pt-32">
      {/* aurora blobs */}
      <div className="pointer-events-none absolute -left-40 top-10 h-96 w-96 animate-aurora rounded-full bg-coral/20 blur-[120px]" />
      <div className="pointer-events-none absolute right-0 top-40 h-[28rem] w-[28rem] animate-aurora rounded-full bg-azure/20 blur-[130px]" style={{ animationDelay: '4s' }} />

      <div className="container-x relative grid items-center gap-12 pb-20 lg:grid-cols-[1.05fr_0.95fr] lg:pb-28">
        {/* left: copy */}
        <div>
          <motion.span custom={0} variants={rise} initial="hidden" animate="show" className="chip mb-6 border-coral/25 !text-coral">
            <Sparkles className="h-4 w-4" /> Daily fresher-job intelligence
          </motion.span>

          <motion.h1 custom={1} variants={rise} initial="hidden" animate="show"
            className="text-[clamp(2.6rem,7vw,5.2rem)] font-extrabold leading-[0.98] tracking-tight">
            <span className="block"><span className="text-white">Fresh</span> <span className="ghost-word">Jobs</span></span>
            <span className="block"><span className="ghost-word">&</span> <span className="text-white">Internships,</span></span>
            <span className="block"><span className="ghost-word">delivered</span> <span className="text-coral">first.</span></span>
          </motion.h1>

          <motion.p custom={2} variants={rise} initial="hidden" animate="show"
            className="mt-6 max-w-xl text-[15px] leading-relaxed text-ash sm:text-base">
            JobFight scans <span className="text-white">26 job boards</span> and <span className="text-white">2,700+ company career pages</span> every
            day, filters for <span className="text-white">freshers only</span>, and emails the best new matches — with direct apply links —
            straight to your inbox.
          </motion.p>

          <motion.div custom={3} variants={rise} initial="hidden" animate="show" className="mt-8 flex flex-wrap items-center gap-3">
            <a href="#early-access" className="btn-primary">Get early access <ArrowRight className="h-4 w-4" /></a>
            <a href="#sources" className="btn-ghost">See our sources</a>
          </motion.div>

          <motion.ul custom={4} variants={rise} initial="hidden" animate="show" className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-[13px] text-ash">
            {['Freshers only — 0–1 yr', 'No login walls', 'Direct apply links', 'A new sheet every day'].map((t) => (
              <li key={t} className="flex items-center gap-2"><BadgeCheck className="h-4 w-4 text-mint" /> {t}</li>
            ))}
          </motion.ul>
        </div>

        {/* right: inbox preview card */}
        <motion.div
          initial={{ opacity: 0, y: 40, rotateX: 8 }}
          animate={{ opacity: 1, y: 0, rotateX: 0 }}
          transition={{ delay: 0.35, duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
          className="relative"
        >
          <div className="animate-float glass p-5 sm:p-6">
            {/* header */}
            <div className="mb-4 flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm">
                <span className="grid h-8 w-8 place-items-center rounded-lg bg-coral/15 text-coral"><MailCheck className="h-4 w-4" /></span>
                <span className="font-semibold">Your JobFight digest</span>
              </div>
              <span className="chip !px-3 !py-1 !text-[11px] border-mint/30 !text-mint">
                <span className="h-1.5 w-1.5 animate-pulseDot rounded-full bg-mint" /> Just sent
              </span>
            </div>

            {/* matched-to tag */}
            <div className="mb-4 flex flex-wrap items-center gap-2 text-[12px]">
              <span className="text-ash">Matched to</span>
              <span className="rounded-lg bg-white/[0.06] px-2.5 py-1 font-medium text-white">Data Analyst</span>
              <span className="rounded-lg bg-white/[0.06] px-2.5 py-1 font-medium text-white">Remote · India</span>
            </div>

            {/* job rows */}
            <div className="space-y-2.5">
              {sampleJobs.map((j, i) => (
                <motion.div
                  key={j.role}
                  initial={{ opacity: 0, x: 20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.7 + i * 0.15, duration: 0.5 }}
                  className="flex items-center gap-3 rounded-2xl border border-white/10 bg-black/25 p-3"
                >
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-sm font-bold text-white" style={{ backgroundColor: j.color + '22', color: j.color }}>
                    {j.co[0]}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[13.5px] font-semibold text-white">{j.role}</div>
                    <div className="flex items-center gap-2 text-[11.5px] text-ash">
                      {j.co} <span className="text-ash/40">•</span> <MapPin className="h-3 w-3" /> {j.loc}
                    </div>
                  </div>
                  <span className="rounded-md px-2 py-0.5 text-[10px] font-bold" style={{ backgroundColor: j.color + '22', color: j.color }}>{j.tag}</span>
                </motion.div>
              ))}
            </div>

            <button className="mt-4 w-full rounded-2xl bg-coral py-3 text-[13.5px] font-semibold text-white shadow-glow transition hover:bg-[#ff6a4f]">
              Open all 20 matches →
            </button>
            <p className="mt-3 text-center text-[11px] text-ash">Delivered to your inbox • every morning</p>
          </div>

          {/* floating badge */}
          <motion.div
            initial={{ opacity: 0, scale: 0.8 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: 1.1 }}
            className="absolute -left-4 bottom-8 hidden rounded-2xl border border-white/10 bg-space2/90 px-4 py-3 shadow-card backdrop-blur sm:block"
          >
            <div className="text-2xl font-extrabold text-white">2,158</div>
            <div className="text-[11px] uppercase tracking-widest text-ash">live roles today</div>
          </motion.div>
        </motion.div>
      </div>
    </section>
  )
}

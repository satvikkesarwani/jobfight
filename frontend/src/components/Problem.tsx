import { motion } from 'framer-motion'
import { Radar, Filter, Send } from 'lucide-react'
import { STEPS } from '../data'

const icons = [Radar, Filter, Send]
const accents = ['#FF5A3C', '#5AA0F2', '#4ADE80']

export default function Problem() {
  return (
    <section id="how" className="space-bg relative py-24">
      <div className="container-x">
        <div className="mx-auto mb-14 max-w-2xl text-center">
          <span className="eyebrow">The problem we solve</span>
          <h2 className="mt-3 text-[clamp(1.8rem,4.5vw,3rem)] font-extrabold leading-tight tracking-tight">
            Job hunting is <span className="ghost-word">endless tabs</span>. <br className="hidden sm:block" />
            We make it <span className="text-coral">one email.</span>
          </h2>
          <p className="mt-4 text-[15px] leading-relaxed text-ash">
            Freshers waste hours refreshing dozens of portals, wading past senior roles and stale posts.
            JobFight does the hunting — you just apply.
          </p>
        </div>

        <div className="grid gap-5 md:grid-cols-3">
          {STEPS.map((s, i) => {
            const Icon = icons[i]
            return (
              <motion.div
                key={s.n}
                initial={{ opacity: 0, y: 30 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.12, duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
                className="glass group relative overflow-hidden p-7"
              >
                <div className="pointer-events-none absolute -right-10 -top-10 h-32 w-32 rounded-full blur-3xl transition-opacity duration-500 group-hover:opacity-100"
                  style={{ backgroundColor: accents[i] + '25', opacity: 0.5 }} />
                <div className="mb-5 flex items-center justify-between">
                  <span className="grid h-12 w-12 place-items-center rounded-2xl" style={{ backgroundColor: accents[i] + '1f', color: accents[i] }}>
                    <Icon className="h-6 w-6" />
                  </span>
                  <span className="text-3xl font-extrabold text-white/10">{s.n}</span>
                </div>
                <h3 className="text-xl font-bold text-white">{s.title}</h3>
                <p className="mt-2.5 text-[14px] leading-relaxed text-ash">{s.body}</p>
              </motion.div>
            )
          })}
        </div>
      </div>
    </section>
  )
}

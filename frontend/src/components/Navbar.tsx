import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { ArrowRight, Linkedin } from 'lucide-react'
import { LINKEDIN_URL } from '../config'

const links = [
  { label: 'How it works', href: '#how' },
  { label: 'Sources', href: '#sources' },
  { label: 'Stories', href: '#stories' },
  { label: 'FAQ', href: '#faq' },
]

export default function Navbar() {
  const [scrolled, setScrolled] = useState(false)
  const [open, setOpen] = useState(false)

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 16)
    window.addEventListener('scroll', onScroll)
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  return (
    <motion.header
      initial={{ y: -70, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
      className={`fixed inset-x-0 top-0 z-50 border-b transition-all duration-300 ${
        scrolled
          ? 'border-white/10 bg-space/85 shadow-card backdrop-blur-2xl'
          : 'border-white/[0.06] bg-space/50 backdrop-blur-xl'
      }`}
    >
      <div className="mx-auto grid h-[4.5rem] max-w-[1480px] grid-cols-[auto_1fr_auto] items-center gap-6 px-5 sm:px-8 lg:px-12">
        {/* left: logo + live status pill */}
        <div className="flex items-center gap-3">
          <a href="#top" className="flex shrink-0 items-center gap-2.5 pl-1">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-coral to-rose text-[17px] font-extrabold text-white shadow-glow">J</span>
            <span className="text-[17px] font-extrabold tracking-tight">
              Job<span className="text-coral">Fight</span>
            </span>
          </a>

          {/* segmented live-status pill — single line, no wrap */}
          <div className="hidden items-center gap-3 whitespace-nowrap rounded-full border border-white/10 bg-black/25 px-4 py-2 text-[12.5px] shadow-ring xl:flex">
            <span className="flex items-center gap-2">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-mint opacity-60" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-mint" />
              </span>
              <span className="font-semibold text-white">2,158</span>
              <span className="text-ash">live roles</span>
            </span>
            <span className="h-3.5 w-px bg-white/10" />
            <span><span className="font-semibold text-white">26</span> <span className="text-ash">sources</span></span>
            <span className="h-3.5 w-px bg-white/10" />
            <span className="font-medium text-mint">Fresh today</span>
          </div>
        </div>

        {/* center: nav links */}
        <nav className="hidden items-center justify-center gap-1 lg:flex">
          {links.map((l) => (
            <a
              key={l.href}
              href={l.href}
              className="rounded-full px-4 py-2 text-[13px] font-medium text-ash transition-colors hover:bg-white/[0.06] hover:text-white"
            >
              {l.label}
            </a>
          ))}
        </nav>

        {/* right: LinkedIn + CTA + mobile toggle */}
        <div className="flex items-center justify-end gap-2.5">
          <a
            href={LINKEDIN_URL}
            target="_blank"
            rel="noreferrer"
            className="hidden items-center gap-2 whitespace-nowrap rounded-xl border border-white/10 bg-white/[0.04] px-4 py-2.5 text-[13px] font-semibold text-white transition-all duration-300 hover:-translate-y-0.5 hover:border-azure/40 hover:bg-white/[0.07] lg:inline-flex"
          >
            <Linkedin className="h-4 w-4 text-azure" /> Follow on LinkedIn
          </a>
          <a
            href="#early-access"
            className="hidden items-center gap-2 whitespace-nowrap rounded-xl bg-coral px-5 py-2.5 text-[13px] font-semibold text-white shadow-glow transition-all duration-300 hover:-translate-y-0.5 hover:bg-[#ff6a4f] sm:inline-flex"
          >
            Get early access <ArrowRight className="h-3.5 w-3.5" />
          </a>
          <button
            aria-label="Menu"
            onClick={() => setOpen((v) => !v)}
            className="grid h-10 w-10 place-items-center rounded-xl border border-white/10 bg-white/[0.04] lg:hidden"
          >
            <div className="space-y-1.5">
              <span className={`block h-0.5 w-5 bg-white transition ${open ? 'translate-y-2 rotate-45' : ''}`} />
              <span className={`block h-0.5 w-5 bg-white transition ${open ? 'opacity-0' : ''}`} />
              <span className={`block h-0.5 w-5 bg-white transition ${open ? '-translate-y-2 -rotate-45' : ''}`} />
            </div>
          </button>
        </div>
      </div>

      {/* mobile dropdown */}
      {open && (
        <motion.nav
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          className="absolute inset-x-4 top-[4.5rem] lg:hidden"
        >
          <div className="glass flex flex-col gap-1 p-3">
            <div className="mb-1 flex items-center gap-2 rounded-xl bg-black/25 px-4 py-2.5 text-[12px]">
              <span className="h-2 w-2 animate-pulseDot rounded-full bg-mint" />
              <span className="font-semibold text-white">2,158</span><span className="text-ash">roles</span>
              <span className="mx-1 text-white/20">·</span>
              <span className="font-semibold text-white">26</span><span className="text-ash">sources</span>
            </div>
            {links.map((l) => (
              <a key={l.href} href={l.href} onClick={() => setOpen(false)} className="rounded-xl px-4 py-3 text-sm font-medium text-white hover:bg-white/5">
                {l.label}
              </a>
            ))}
            <a href={LINKEDIN_URL} target="_blank" rel="noreferrer" className="mt-1 flex items-center justify-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-4 py-3 text-sm font-semibold text-white">
              <Linkedin className="h-4 w-4 text-azure" /> Follow on LinkedIn
            </a>
            <a href="#early-access" onClick={() => setOpen(false)} className="btn-primary mt-1 w-full">Get early access</a>
          </div>
        </motion.nav>
      )}
    </motion.header>
  )
}

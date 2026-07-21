import { Linkedin, ArrowUpRight } from 'lucide-react'
import { LINKEDIN_URL } from '../config'

export default function Footer() {
  return (
    <footer className="border-t border-white/10 bg-space2/60">
      <div className="container-x py-14">
        <div className="flex flex-col items-start justify-between gap-10 md:flex-row">
          <div className="max-w-sm">
            <a href="#top" className="flex items-center gap-2">
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-coral to-rose text-lg font-extrabold text-white">J</span>
              <span className="text-lg font-extrabold tracking-tight">Job<span className="text-coral">Fight</span></span>
            </a>
            <p className="mt-4 text-[13.5px] leading-relaxed text-ash">
              Fresh jobs & internships, first. We scan the whole web daily so freshers can just open, filter and apply.
            </p>
            <a href={LINKEDIN_URL} target="_blank" rel="noreferrer"
              className="mt-5 inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-4 py-2.5 text-[13px] font-semibold text-white transition hover:border-white/25">
              <Linkedin className="h-4 w-4 text-azure" /> Follow on LinkedIn <ArrowUpRight className="h-3.5 w-3.5 text-ash" />
            </a>
          </div>

          <div className="grid grid-cols-2 gap-10 text-[13.5px] sm:grid-cols-3">
            <div>
              <div className="mb-3 text-[11px] font-semibold uppercase tracking-widest text-ash">Product</div>
              <ul className="space-y-2.5 text-white/80">
                <li><a href="#how" className="hover:text-coral">How it works</a></li>
                <li><a href="#sources" className="hover:text-coral">Sources</a></li>
                <li><a href="#stories" className="hover:text-coral">Stories</a></li>
              </ul>
            </div>
            <div>
              <div className="mb-3 text-[11px] font-semibold uppercase tracking-widest text-ash">Get started</div>
              <ul className="space-y-2.5 text-white/80">
                <li><a href="#early-access" className="hover:text-coral">Early access</a></li>
                <li><a href="#faq" className="hover:text-coral">FAQ</a></li>
              </ul>
            </div>
            <div>
              <div className="mb-3 text-[11px] font-semibold uppercase tracking-widest text-ash">Daily</div>
              <ul className="space-y-2.5 text-white/80">
                <li className="text-mint">✓ 26 sources</li>
                <li className="text-mint">✓ Freshers only</li>
                <li className="text-mint">✓ Direct links</li>
              </ul>
            </div>
          </div>
        </div>

        <div className="mt-12 flex flex-col items-center justify-between gap-3 border-t border-white/10 pt-6 text-[12px] text-ash sm:flex-row">
          <span>© {new Date().getFullYear()} JobFight. Built for freshers.</span>
          <span>Made with care · Fresh roles, first.</span>
        </div>
      </div>
    </footer>
  )
}

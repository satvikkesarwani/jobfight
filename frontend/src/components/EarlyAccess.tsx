import { useEffect, useMemo, useRef, useState } from 'react'
import { motion } from 'framer-motion'
import { Search, X, Check, Loader2, MailCheck, ChevronDown, Sparkles } from 'lucide-react'
import { ROLE_OPTIONS } from '../data'
import { LEADS_ENDPOINT } from '../config'

type Status = 'idle' | 'sending' | 'done' | 'error'

const emailOk = (e: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e.trim())

export default function EarlyAccess() {
  const [email, setEmail] = useState('')
  const [roles, setRoles] = useState<string[]>([])
  const [query, setQuery] = useState('')
  const [openList, setOpenList] = useState(false)
  const [location, setLocation] = useState('')
  const [status, setStatus] = useState<Status>('idle')
  const [err, setErr] = useState('')
  const boxRef = useRef<HTMLDivElement>(null)

  // Close the role dropdown on outside-click or Escape.
  useEffect(() => {
    function onDown(e: MouseEvent) {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpenList(false)
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setOpenList(false)
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return ROLE_OPTIONS.filter((r) => !roles.includes(r) && (!q || r.toLowerCase().includes(q))).slice(0, 8)
  }, [query, roles])

  const addRole = (r: string) => {
    const v = r.trim()
    if (!v || roles.includes(v)) return
    setRoles((s) => [...s, v])
    setQuery('')
  }
  const removeRole = (r: string) => setRoles((s) => s.filter((x) => x !== r))

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setErr('')
    if (!emailOk(email)) return setErr('Please enter a valid email address.')
    if (roles.length === 0) return setErr('Pick at least one preferred role.')

    setStatus('sending')
    const payload = {
      email: email.trim(),
      roles: roles.join(', '),
      location: location.trim() || 'Remote / India',
      source: 'website-early-access',
    }
    try {
      if (LEADS_ENDPOINT) {
        await fetch(LEADS_ENDPOINT, {
          method: 'POST',
          mode: 'no-cors',
          headers: { 'Content-Type': 'text/plain;charset=utf-8' },
          body: JSON.stringify(payload),
        })
      } else {
        // demo mode — no endpoint wired yet
        console.log('[JobFight early-access lead]', payload)
        await new Promise((r) => setTimeout(r, 700))
      }
      setStatus('done')
    } catch {
      setStatus('error')
      setErr('Something went wrong. Please try again.')
    }
  }

  if (status === 'done') {
    return (
      <section id="early-access" className="space-bg relative py-24">
        <div className="container-x">
          <motion.div initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} className="glass mx-auto max-w-lg p-10 text-center">
            <span className="mx-auto mb-5 grid h-16 w-16 place-items-center rounded-2xl bg-mint/15 text-mint">
              <MailCheck className="h-8 w-8" />
            </span>
            <h3 className="text-2xl font-extrabold text-white">You're on the list! 🎉</h3>
            <p className="mt-3 text-[14px] leading-relaxed text-ash">
              We'll start emailing <span className="text-white">{email}</span> the freshest{' '}
              <span className="text-white">{roles.slice(0, 3).join(', ')}</span> roles in{' '}
              <span className="text-white">{location || 'Remote / India'}</span> — matched just for you.
            </p>
            <button onClick={() => { setStatus('idle'); setEmail(''); setRoles([]); setLocation('') }} className="btn-ghost mt-6">
              Add another
            </button>
          </motion.div>
        </div>
      </section>
    )
  }

  return (
    <section id="early-access" className="space-bg relative overflow-hidden py-24">
      <div className="pointer-events-none absolute -right-32 top-10 h-96 w-96 animate-aurora rounded-full bg-coral/15 blur-[130px]" />
      <div className="container-x relative grid items-center gap-12 lg:grid-cols-[0.95fr_1.05fr]">
        {/* left pitch */}
        <div>
          <span className="eyebrow">Free · No spam · Unsubscribe anytime</span>
          <h2 className="mt-3 text-[clamp(1.9rem,4.5vw,3.2rem)] font-extrabold leading-tight tracking-tight">
            Get <span className="text-coral">early access</span> to your daily job digest
          </h2>
          <p className="mt-4 max-w-md text-[15px] leading-relaxed text-ash">
            Tell us your preferred roles and location once. We'll email you the best new fresher jobs & internships —
            ranked and matched — every morning.
          </p>
          <ul className="mt-6 space-y-3 text-[14px] text-white/85">
            {['Personalised to your exact role & city', 'Only genuine fresher & internship roles', 'Direct apply links — no login walls'].map((t) => (
              <li key={t} className="flex items-center gap-3"><span className="grid h-5 w-5 place-items-center rounded-full bg-mint/20 text-mint"><Check className="h-3 w-3" /></span> {t}</li>
            ))}
          </ul>
        </div>

        {/* right form */}
        <motion.form
          onSubmit={submit}
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.7 }}
          className="glass p-6 sm:p-8"
        >
          <div className="mb-5 flex items-center gap-2 text-sm font-semibold text-white">
            <Sparkles className="h-4 w-4 text-coral" /> Join the early-access list
          </div>

          {/* email */}
          <label className="mb-1.5 block text-[12px] font-medium uppercase tracking-wider text-ash">Your email</label>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@gmail.com" className="field mb-5" />

          {/* roles searchable multiselect */}
          <label className="mb-1.5 block text-[12px] font-medium uppercase tracking-wider text-ash">Preferred roles</label>
          <div ref={boxRef} className="relative mb-5">
            {roles.length > 0 && (
              <div className="mb-2 flex flex-wrap gap-2">
                {roles.map((r) => (
                  <span key={r} className="flex items-center gap-1.5 rounded-xl bg-coral/15 px-3 py-1.5 text-[12.5px] font-medium text-coral">
                    {r}
                    <button type="button" onClick={() => removeRole(r)} className="text-coral/70 hover:text-coral"><X className="h-3.5 w-3.5" /></button>
                  </span>
                ))}
              </div>
            )}
            <div className="relative">
              <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-ash/60" />
              <input
                value={query}
                onChange={(e) => { setQuery(e.target.value); setOpenList(true) }}
                onFocus={() => setOpenList(true)}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); if (filtered[0]) addRole(filtered[0]); else if (query.trim()) addRole(query) } }}
                placeholder="Search or type a role…"
                className="field pl-11 pr-10"
              />
              <ChevronDown className={`pointer-events-none absolute right-4 top-1/2 h-4 w-4 -translate-y-1/2 text-ash/60 transition ${openList ? 'rotate-180' : ''}`} />
            </div>

            {openList && filtered.length > 0 && (
              <div className="absolute z-20 mt-2 max-h-60 w-full overflow-auto rounded-2xl border border-white/10 bg-space2/95 p-1.5 shadow-card backdrop-blur-xl">
                {filtered.map((r) => (
                  <button type="button" key={r} onClick={() => { addRole(r); setOpenList(true) }}
                    className="flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-left text-[13.5px] text-white/90 hover:bg-white/[0.06]">
                    {r} <span className="text-[11px] text-ash">add</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* location */}
          <label className="mb-1.5 block text-[12px] font-medium uppercase tracking-wider text-ash">Preferred location</label>
          <input value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Bengaluru, Remote, Hyderabad" className="field mb-5" />

          {err && <p className="mb-4 rounded-xl bg-coral/10 px-4 py-2.5 text-[13px] text-coral">{err}</p>}

          <button type="submit" disabled={status === 'sending'} className="btn-primary w-full disabled:opacity-70">
            {status === 'sending' ? <><Loader2 className="h-4 w-4 animate-spin" /> Joining…</> : <>Get early access</>}
          </button>
          <p className="mt-3 text-center text-[11px] text-ash">We'll never share your email. One-click unsubscribe.</p>
        </motion.form>
      </div>
    </section>
  )
}

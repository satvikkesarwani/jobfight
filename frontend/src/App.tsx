import Navbar from './components/Navbar'
import Hero from './components/Hero'
import Pipeline from './components/Pipeline'
import Problem from './components/Problem'
import Testimonials from './components/Testimonials'
import EarlyAccess from './components/EarlyAccess'
import FAQ from './components/FAQ'
import Footer from './components/Footer'

export default function App() {
  return (
    <div className="relative min-h-screen overflow-hidden bg-space">
      <Navbar />
      <main>
        <Hero />
        <Pipeline />
        <Problem />
        <Testimonials />
        <EarlyAccess />
        <FAQ />
      </main>
      <Footer />
    </div>
  )
}

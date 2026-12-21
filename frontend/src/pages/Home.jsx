
import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import Navbar from '../components/layout/Navbar'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import { Trophy, Users, MapPin, Moon, Zap } from 'lucide-react'

const branches = [
  { name: 'Gulshan-e-Iqbal', code: 'GUL', area: 'University Road', highlight: 'Main Oval + Floodlit Nets' },
  { name: 'DHA Phase 6', code: 'DHA', area: 'Near Seaview', highlight: 'Indoor Nets + Turf' },
  { name: 'North Nazimabad', code: 'NNZ', area: 'Block H', highlight: 'Central Ground + Practice Nets' },
]

const programs = [
  { title: 'Morning Batches', time: '6:00 – 8:00 AM', desc: 'Skill foundation for U-13 & U-16' },
  { title: 'Evening Sessions', time: '4:00 – 7:00 PM', desc: 'Competitive pathway training' },
  { title: 'Floodlight Night Nets', time: '8:00 – 10:00 PM', desc: 'Pro-style nets under lights' },
]

export default function Home() {
  return (
    <div className="min-h-screen bg-cams-deep">
      <Navbar />

      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-br from-emerald-900/30 via-slate-950 to-slate-950" />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-emerald-500/10 via-transparent to-transparent" />

        <div className="relative mx-auto max-w-7xl px-4 py-20 lg:py-28">
          <motion.div
            initial={{ opacity: 0, y: 30 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7 }}
            className="max-w-3xl"
          >
            <p className="mb-4 text-sm font-semibold uppercase tracking-widest text-emerald-400">
              Karachi · Multi-Branch Academy
            </p>

            <h1 className="text-4xl font-extrabold leading-tight text-white sm:text-5xl lg:text-6xl">
              Cricket Academy{' '}
              <span className="bg-gradient-to-r from-emerald-400 to-emerald-300 bg-clip-text text-transparent">
                Management System
              </span>
            </h1>

            <p className="mt-5 max-w-2xl text-lg leading-relaxed text-slate-300">
              From grassroots to professional pathways. Train under floodlights at Gulshan, DHA Phase 6 & North Nazimabad with expert coaching.
            </p>

            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/trials">
                <Button className="!px-6 !py-3">
                  Apply for Trial
                </Button>
              </Link>

              <Link to="/programs">
                <Button variant="outline" className="!px-6 !py-3">
                  View Programs
                </Button>
              </Link>
            </div>
          </motion.div>
        </div>
      </section>

      {/* Stats strip */}
      <section className="border-y border-white/5 bg-slate-900/40">
        <div className="mx-auto grid max-w-7xl grid-cols-2 gap-4 px-4 py-8 sm:grid-cols-4">
          {[
            { icon: Building, label: '3 Branches', sub: 'Across Karachi' },
            { icon: Users, label: '200+ Players', sub: 'Active athletes' },
            { icon: Trophy, label: 'Elite Coaches', sub: 'PCB certified' },
            { icon: Moon, label: 'Floodlights', sub: 'Night nets daily' },
          ].map((s, i) => (
            <div key={i} className="flex items-center gap-3">
              <s.icon className="h-8 w-8 text-emerald-400" />
              <div>
                <p className="font-bold text-white">{s.label}</p>
                <p className="text-xs text-slate-400">{s.sub}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Branches */}
      <section className="mx-auto max-w-7xl px-4 py-16">
        <h2 className="mb-2 text-2xl font-bold text-white">Our Branches</h2>
        <p className="mb-8 text-slate-400">One academy. Three world-class facilities across Karachi.</p>
        <div className="grid gap-5 md:grid-cols-3">
          {branches.map((b, i) => (
            <Card key={i}>
              <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-500/15 text-sm font-bold text-emerald-400">
                {b.code}
              </div>
              <h3 className="text-lg font-semibold text-white">{b.name}</h3>
              <p className="text-sm text-slate-400">{b.area}</p>
              <p className="mt-2 text-sm text-emerald-400">{b.highlight}</p>
            </Card>
          ))}
        </div>
      </section>

      {/* Programs */}
      <section className="bg-slate-900/30 py-16">
        <div className="mx-auto max-w-7xl px-4">
          <h2 className="mb-2 text-2xl font-bold text-white">Programs & Batches</h2>
          <p className="mb-8 text-slate-400">Morning, evening & floodlight night nets for every age group.</p>
          <div className="grid gap-5 md:grid-cols-3">
            {programs.map((p, i) => (
              <Card key={i}>
                <Zap className="mb-3 h-6 w-6 text-amber-400" />
                <h3 className="font-semibold text-white">{p.title}</h3>
                <p className="text-sm text-emerald-400">{p.time}</p>
                <p className="mt-2 text-sm text-slate-400">{p.desc}</p>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="mx-auto max-w-7xl px-4 py-16 text-center">
        <h2 className="text-3xl font-bold text-white">Ready to join?</h2>
        <p className="mx-auto mt-3 max-w-md text-slate-400">
          Book a free trial session at any of our Karachi branches.
        </p>
        <Link to="/trials" className="mt-6 inline-block">
          <Button className="!px-8 !py-3">Start Trial Application</Button>
        </Link>
      </section>

      <footer className="border-t border-white/5 py-8 text-center text-sm text-slate-500">
        © {new Date().getFullYear()} Cricket Academy Management System · Karachi · CAMS
      </footer>
    </div>
  )
}

function Building(props) {
  return <MapPin {...props} />
}

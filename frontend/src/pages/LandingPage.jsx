import { motion } from 'motion/react'
import { Link } from 'react-router-dom'
import { Card, Pill, Waveform } from '../components/ui'

const STEPS = [
  {
    index: '01',
    title: 'Upload a recording',
    text: 'An English lecture, meeting or discussion. mp3, wav, m4a or flac, up to 24 MB.',
  },
  {
    index: '02',
    title: 'We transcribe and structure it',
    text: 'Speech becomes text, then clean notes: sections and revision questions, or key points and action items.',
  },
  {
    index: '03',
    title: 'Get it by email',
    text: 'The finished Markdown document lands in your inbox. You can close the tab meanwhile.',
  },
]

const container = { hidden: {}, show: { transition: { staggerChildren: 0.08 } } }
const item = { hidden: { opacity: 0, y: 16 }, show: { opacity: 1, y: 0, transition: { duration: 0.4 } } }

export default function LandingPage() {
  return (
    <div className="flex flex-col gap-16 md:gap-24">
      <section className="grid items-center gap-10 md:grid-cols-[1.1fr_1fr]">
        <motion.div variants={container} initial="hidden" animate="show" className="flex flex-col gap-6">
          <motion.div variants={item}>
            <Pill tone="active" pulse>
              Audio to notes
            </Pill>
          </motion.div>
          <motion.h1 variants={item} className="text-4xl leading-tight font-bold tracking-tight md:text-5xl md:leading-[3.5rem]">
            Turn your recordings into{' '}
            <span className="bg-gradient-to-r from-violet to-cyan bg-clip-text text-transparent">clear, structured notes</span>
          </motion.h1>
          <motion.p variants={item} className="max-w-xl text-lg leading-7 text-body">
            Upload a lecture or a meeting. We transcribe it, organise it into a clean document and email it to you.
          </motion.p>
          <motion.div variants={item} className="flex flex-wrap gap-3">
            <Link
              to="/register"
              className="rounded-control bg-indigo px-5 py-3 text-sm font-semibold text-signal transition hover:bg-indigo-hover hover:shadow-glow-strong"
            >
              Get started, it is free
            </Link>
            <Link
              to="/login"
              className="rounded-control border border-line-strong bg-card px-5 py-3 text-sm text-body transition hover:bg-raised hover:text-signal"
            >
              I already have an account
            </Link>
          </motion.div>
        </motion.div>

        <motion.div initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.5, delay: 0.15 }}>
          <Card className="relative overflow-hidden p-6 shadow-glow">
            <div className="mb-5 flex items-center justify-between">
              <span className="font-mono text-xs tracking-wide text-muted">lecture-week-3.m4a</span>
              <Pill tone="active" pulse>
                Transcribing
              </Pill>
            </div>
            <Waveform bars={40} className="h-20" />
            <div className="mt-6 space-y-2.5">
              {[92, 78, 85, 60].map((width, index) => (
                <motion.div
                  key={index}
                  className="h-2.5 rounded-full bg-raised"
                  initial={{ width: 0 }}
                  animate={{ width: `${width}%` }}
                  transition={{ duration: 0.9, delay: 0.4 + index * 0.15, ease: 'easeOut' }}
                />
              ))}
            </div>
            <div className="mt-6 flex items-center justify-between border-t border-line pt-4 font-mono text-[11px] tracking-wider text-placeholder uppercase">
              <span>course notes</span>
              <span className="text-cyan">result.md → inbox</span>
            </div>
          </Card>
        </motion.div>
      </section>

      <motion.section
        variants={container}
        initial="hidden"
        whileInView="show"
        viewport={{ once: true, margin: '-80px' }}
        className="grid gap-4 md:grid-cols-3"
      >
        {STEPS.map((step) => (
          <motion.div key={step.index} variants={item} whileHover={{ y: -4 }}>
            <Card className="h-full p-6 transition-colors hover:border-line-strong hover:shadow-glow">
              <span className="font-mono text-xs text-violet">{step.index}</span>
              <h3 className="mt-3 text-lg font-semibold">{step.title}</h3>
              <p className="mt-2 text-sm leading-6 text-muted">{step.text}</p>
            </Card>
          </motion.div>
        ))}
      </motion.section>
    </div>
  )
}

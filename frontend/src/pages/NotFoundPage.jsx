import { Link } from 'react-router-dom'
import { Card, Waveform } from '../components/ui'

export default function NotFoundPage() {
  return (
    <div className="mx-auto max-w-md pt-10">
      <Card className="flex flex-col items-center gap-5 p-8 text-center">
        <Waveform active={false} bars={20} className="h-8" />
        <span className="font-mono text-sm text-violet">404</span>
        <h1 className="text-2xl font-semibold">This page does not exist</h1>
        <Link to="/" className="rounded-control bg-indigo px-5 py-2.5 text-sm font-semibold text-signal transition hover:bg-indigo-hover">
          Back to the start
        </Link>
      </Card>
    </div>
  )
}

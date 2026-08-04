import { useEffect, useState } from 'react'
import { motion, useMotionValue, useTransform, animate } from 'framer-motion'

function colorFor(score: number): string {
  if (score >= 60) return '#EF4444'
  if (score >= 25) return '#F59E0B'
  return '#10B981'
}

export function RiskScore({ score }: { score: number }) {
  const motionValue = useMotionValue(0)
  const rounded = useTransform(motionValue, (v) => Math.round(v))
  const [display, setDisplay] = useState(0)

  useEffect(() => {
    const controls = animate(motionValue, score, { duration: 1.2, ease: 'easeOut' })
    const unsubscribe = rounded.on('change', (v) => setDisplay(v))
    return () => {
      controls.stop()
      unsubscribe()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [score])

  return (
    <div className="flex items-center gap-4">
      <motion.div
        className="h-20 w-20 rounded-full border-4 flex items-center justify-center text-xl font-bold"
        style={{ borderColor: colorFor(score), color: colorFor(score) }}
      >
        {display}
      </motion.div>
      <div>
        <p className="text-sm font-semibold text-slate-300">Risk Score</p>
        <p className="text-xs text-slate-500">0-100, weighted by finding severity</p>
      </div>
    </div>
  )
}

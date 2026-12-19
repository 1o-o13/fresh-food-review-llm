import type { ReactNode } from 'react'
import type { Status } from './api'

const tone: Record<Status, string> = {
  미검토: 'border-control text-muted',
  승인: 'border-leaf bg-leaf-soft text-leaf-deep',
  수정: 'border-edit bg-edit-soft text-edit',
}

export const StatusTag = ({ status }: { status: Status }) => (
  <span className={`shrink-0 rounded border px-1.5 text-sm ${tone[status]}`}>{status}</span>
)

export function Failed({ message, retry }: { message: string; retry: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-md bg-danger-soft p-4 text-danger">
      <p>{message}</p>
      <button className="control text-ink" onClick={retry}>
        다시 불러오기
      </button>
    </div>
  )
}

export const Loading = ({ rows }: { rows: number }) => (
  <div role="status" className="grid gap-3 p-4">
    <span className="sr-only">불러오는 중</span>
    {Array.from({ length: rows }, (_, i) => (
      <div key={i} className="h-10 rounded bg-line motion-safe:animate-pulse" />
    ))}
  </div>
)

export const Panel = ({ title, note, children }: { title: string; note: string; children: ReactNode }) => (
  <section className="rounded-lg border border-line bg-panel p-5">
    <h2 className="text-lg font-semibold">{title}</h2>
    <p className="mt-1 text-sm text-muted">{note}</p>
    <div className="mt-4">{children}</div>
  </section>
)

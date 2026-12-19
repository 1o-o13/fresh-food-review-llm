import { useCallback, useEffect, useState } from 'react'

export type YN = 'Y' | 'N'
export type Status = '미검토' | '승인' | '수정'

export interface Values {
  is_food: YN
  category: string
  has_complaint: YN
  main: string
  sub: string
  action: string | null
  gave_up: YN | null
}
export type Field = keyof Values

export interface Review extends Values {
  id: number
  code: string
  rating: number
  body: string
  status: Status
}

export interface Detail {
  current: Review
  ai: {
    classification: Omit<Values, 'action' | 'gave_up'> & { prompt_version: string; reason: string }
    action: { action: string; gave_up: YN; reason: string } | null
  }
  corrections: { field: Field; before: string | null; after: string; reason: string; source: string | null; created_at: string }[]
  approval: { source: string; created_at: string } | null
}

export interface Options {
  batches: string[]
  status: Status[]
  category: string[]
  main: string[]
  action: string[]
}

export interface Stats {
  total: number
  food: number
  complaints: number
  gave_up: number
  by_type: { main: string; count: number }[]
  by_category: { category: string; food: number; complaints: number }[]
  by_action: { action: string; count: number }[]
  by_status: { status: Status; count: number }[]
}

export interface Change {
  field: Field
  before: string | null
  after: string
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new Error('서버에 연결하지 못했어요. API 서버가 켜져 있는지 확인해 주세요.')
  }
  if (!res.ok) {
    const detail = await res.json().then((b) => b.detail, () => null)
    throw new Error(typeof detail === 'string' ? detail : `요청을 처리하지 못했어요 (오류 ${res.status})`)
  }
  return res.json()
}

export const send = (method: 'POST' | 'DELETE', path: string, body?: object) =>
  request(path, { method, headers: { 'Content-Type': 'application/json' }, body: body && JSON.stringify(body) })

/** 주소의 데이터를 불러온다. 주소가 바뀌면 이전 요청은 버리고, 새 값이 올 때까지 이전 값을 보여 준다. */
export function useFetch<T>(path: string) {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true })
  const [round, setRound] = useState(0)
  useEffect(() => {
    const stop = new AbortController()
    setState((s) => ({ data: s.data, loading: true }))
    request<T>(path, { signal: stop.signal }).then(
      (data) => !stop.signal.aborted && setState({ data, loading: false }),
      (e: Error) => !stop.signal.aborted && setState({ error: e.message, loading: false }),
    )
    return () => stop.abort()
  }, [path, round])
  return { ...state, reload: useCallback(() => setRound((n) => n + 1), []) }
}
